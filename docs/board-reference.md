<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · Go to the part you need

# The board and its notes

What each column, card and note holds, and who writes it. [Daily use](daily-use.md) says what to do with them.

| For | Go to |
|---|---|
| The board | [Statuses](#statuses) · [What the watcher does](#what-the-watcher-does) · [The board](#the-board) · [Cards you add](#cards-you-add) |
| Its notes | [Role notes](#role-notes) · [Role properties](#role-properties) · [The run note](#the-run-note) |

<a id="statuses"></a>

## 🚦 Statuses

Each column of the board is a value of a role's `status`, in this order:

| Status | Set by | Means | Colour |
|---|---|---|---|
| To add | You | Add this advert. On a role's card: research its company again | Yellow |
| Adding | The watcher | That is being done | Yellow |
| Add failed | The watcher | `why_failed` on the card says why | Red |
| Shortlisted | A run, `./rolecrawl add`, the watcher or `./rolecrawl restore`. You, to undo a draft | A role for you to decide on | Cyan |
| To draft | You, or an advert added with "Draft when added" or `--draft` | Write the CV and cover letter | Yellow |
| Drafting | The watcher, or `./rolecrawl draft` | They are being written | Yellow |
| Draft failed | The watcher, or `./rolecrawl draft` | `Application` says why, under "Reread before you send" | Red |
| Ready to apply | The watcher, or `./rolecrawl draft` | They are written and checked | Blue |
| Applied | You | You have applied | Purple |
| Interviewing | You | You are in the interviews | Yellow |
| Offer | You | You have an offer | Green |
| Rejected | You | The employer said no | Red |
| Not applying | You | You do not want it, and it goes to `Archive/` | Orange |

A card you add also has the status Added, once its role is there. That is no column, so the card leaves the board. If a card is at Generate, the name of To draft before 5.0.0, [upgrade](upgrading.md#upgrade) and rolecrawl renames it.

<a id="what-the-watcher-does"></a>

## 👀 What the watcher does

`./rolecrawl watch` is the part of rolecrawl that acts on your board, and `./rolecrawl schedule` keeps it going. It looks every two seconds:

| When it finds | It does this |
|---|---|
| A card you add, in To add | Adds the advert, once nobody has changed the card for 30 seconds. One card at a time |
| A role's card that you moved back into To add | Puts its documents in the bin, researches its company again, and ends in Shortlisted |
| A card in To draft | Drafts the CV and letter, and checks them. It does up to `draft_workers` at once |
| A card that you moved back into Shortlisted after its draft | Puts the CV and letter in [the bin](undo.md#the-bin) |
| A card in Applied with no date | Writes the day in `applied` |
| A card in Not applying | Moves the role to `Archive/` |
| A draft whose HTML you changed | Prints its PDF again, and checks it |

It waits a minute before it takes anything away, archives a role or writes a date, so that you can put a slip right. From Applied on, a role's documents [never go to the bin](undo.md#what-is-deleted-and-what-never-is).

### When a card is not where you put it

| What you see | Why |
|---|---|
| Back in To add or To draft | Your AI assistant is out of reach, or a check stopped the work. [It goes on by itself](how-it-works.md#when-the-ai-is-out-of-reach) |
| In Add failed | It could not be added, or was stopped three times in a row. `why_failed` says why |
| Back in Shortlisted, with the old research | The advert has closed or cannot be read, or the research failed. The Log says which |
| Back in its column, with nothing done | It was not certain [that you moved it](undo.md#when-a-card-moves-back-and-nothing-goes) |
| On no column | Its status is none of the board's. `Status.md` names the one that you may have meant |
| Nothing moves | The watcher is stopped, the vault is away, or `./rolecrawl init` has to finish first. `Status.md` says which |

[The board and the watcher](development/board-and-watcher.md#what-the-watcher-does-case-by-case) has every case.

<a id="which-day-it-writes"></a>

### The day in applied

It is the day you moved the card into Applied, also when the watcher was off and nothing else in the note has changed since.

For a move on another device, it depends on your sync tool. One that keeps a note's time, as Syncthing and LiveSync do, gives the day you made the move. With others, it is the day the note arrived.

The watcher's computer sets the time zone. A container is on UTC until you set `TZ` ([Quick start](deployment.md#quick-start), step 2), so a move late in the evening can get the wrong day.

### When the date stays empty

The watcher leaves `applied` empty when it cannot know the day, and then you can type it. That is so in these cases:

- The card was in Applied when the watcher first read it, or you moved it on within a minute.
- It came to Applied from Interviewing, Offer or Rejected, or went straight to one of those.
- It had been in one of those four columns for a minute or more before, and left with no date.
- You brought the role back from `Archive/`, and may have applied for it before.
- The move came late, by a sync tool or with the watcher off, with other changes or beside a date of your own.
- The sync tool brought an older copy, the disk was full, or the clock was hours ahead.
- You wrote a comment beside it, as in `applied: # ask Sam`.

<a id="the-board"></a>

## 📋 The board

The **Pipeline** view is the board. A card shows only what decides your next move:

| On the card | Properties | Such as |
|---|---|---|
| Company and role | `company`, `role` | A link to the role's `Index` note |
| Fit | `skills`, `values` | "Skills High", in the colour of the rating |
| Location | `location` | "Remote, UK" |
| Pay | `pay_min`, `pay_max`, `pay_advertised` | "€60k to €85k", with "(market)" after an estimate. Else the advert's words, such as "€600 per day", or "Pay unknown" |
| After the pay | `listing`, `closes`, `advert_changed` | "Advert closed", or "Closes 14 Jan", orange in the last week and red once past. "Advert changed" after an edit |
| Advert link | `advert` | Where you paste the link on a card you add |
| Motivation | `motivation` | Your own sentence. In Shortlisted, "Add motivation" until there is one |
| Draft when added | `draft_when_added` | A box to tick on a card you add |

You cannot type on a card. Open it or use a table, where you can also change a status [without dragging](daily-use.md#move-a-card-without-dragging). A long value is cut off at the card's edge, and Obsidian shows every column, the empty ones too.

The other views are tables:

| View | Roles | To |
|---|---|---|
| Open roles | Those you have not applied for | Compare them, and type a motivation or a status |
| Applied | From Applied on | See when you applied and where each one is, and change that |
| All roles | Every one | See how the pay was worked out, how sure the review was, and why you said no |

<a id="cards-you-add"></a>

## ➕ Cards you add

The plus on the To add column makes a card for [an advert that you found](add-an-advert.md). It is a note in `Roles/`, named after the title you type.

| Property | Written by | What it holds |
|---|---|---|
| `advert` | You | "Advert link": the advert's address, which it cannot do without |
| `draft_when_added` | You | "Draft when added": tick it, and the new role is added in To draft instead of Shortlisted |
| `why_failed` | The watcher | Why it could not be added |
| `added` | The watcher | A link to the role's `Index` note |

- **The title** is taken for the company's name, unless it is still "Untitled".
- **The body**, below the properties, is taken for the advert's text.
- **A role you had already** keeps its status, and `added` links to it.
- **With text that you pasted,** it goes to Add failed instead if the title names no company, or the text differs from that role's advert.
- **In any other column,** a card you add is left alone, and leaves the board.

A minute after it is Added, the card goes to [the bin](undo.md#the-bin). One that you changed [stays](development/board-and-watcher.md#a-card-once-its-role-is-there), and you can delete it.

<a id="role-notes"></a>

## 📓 Role notes

Each role is a folder in `Roles/`, named "Company, Role - Location". The location is your country, your region or Worldwide, and is left out when the advert gives none or the job's title has it. In the folder are five notes, and each answers one question:

| Note | The question | Its parts, in order |
|---|---|---|
| `Index` | Do I want this job? | At a glance, Why it fits, Where you fall short, Check before you apply, What to do next, My notes |
| `Company` | Who are they, and is anything wrong? | At a glance, Red flags, and [seven more](#in-company) |
| `Application` | Is it ready to send? | Reread before you send, Documents, The reason your letter gives, Log |
| `Preparation` | What will they ask me? | What they want most, and [four more](#in-preparation) |
| `Ad` | What does the advert say? | The advert word for word, with its link, the date and where the text was read |

Every role has these parts, in this order. One with nothing in it stays, and says "Not found", "Not given" or "None".

### In Index

| Part | What it gives you |
|---|---|
| At a glance | Your rules, place, pay, contract, closing date and two ratings. Exact figures and full reasons are folded below |
| Why it fits | The reason for each rating |
| Where you fall short | The main gap, then what you lack, what you have in part, and what is only nice to have |
| Check before you apply | What to ask or look up, each with a box to tick |
| What to do next | Where to move the card |
| My notes | Yours: rolecrawl never writes there, and a draft reads it |

"Your rules" says "Passes", or which kinds of rule would have left out a role that you added.

### In Company

It has the quick research of a run, until a draft needs more. A link shows where a fact came from.

| Part | What it gives you |
|---|---|
| At a glance | What they do, their size and stage, where they hire, and what they value |
| Red flags | Each with why it matters to you, and what to ask |
| The team, How they interview, Working there | What the advert and their own pages say |
| Benefits | Pay, time off, money, health and family, and learning |
| What employees say | On Hacker News, Reddit and blogs |
| News and awards | News from the last year, and certificates that others gave them |
| Not found | What nobody could find or open |

### In Application

| Part | What it gives you |
|---|---|
| Reread before you send | What the checks were not sure of, with boxes to tick. After a failed draft, what to correct |
| Documents | Your CV, letter and other files, with a link to read each and one to change it |
| The reason your letter gives | Why it says you want the job. If that is not true, write your own in `motivation` |
| Log | What was done with the role, the newest first. It counts what to reread, and the first part lists it |

If you rename a role's folder outside Obsidian, delete the links to its old name under Documents yourself.

### In Preparation

It fills up with the first draft, or with `./rolecrawl research`.

| Part | What it gives you |
|---|---|
| What they want most | Four to six things, the most wanted first, and how strong your evidence is for each |
| If they ask about a gap | An honest answer to have ready |
| Your best examples | What you did for the wants where your evidence is strong |
| Questions to ask them | For the interview |
| What the letter was written from | All of the research for it, folded. A draft reads it here |

The gaps are for you alone, as [the letter never names one](application-rules.md#what-the-letter-says-about-gaps).

### What you type in a note

It is kept. When research or a draft replaces a part that you may have changed, the old text is folded under **Earlier research** at the end. No draft reads that, so delete what you do not need.

Research that you did not change goes when newer research replaces it. If it had more than the new one, a copy is in [the bin](undo.md#the-bin).

Write why you want the job in `motivation`, and anything else under My notes in `Index`. A draft reads both.

<a id="roles-from-an-older-version"></a>

### Roles from an older version

They have other headings, such as Summary, Fit and Before you apply, and no `Preparation`. rolecrawl goes on writing them that way.

| In an older role | Look in |
|---|---|
| What to reread, and what failed | The last line of the Log |
| What they want most, and answers about gaps | `Application` |
| Pay, and when the advert was posted | Details, in `Index` |

`./rolecrawl init` can [give them the headings above](older-roles.md).

<a id="role-properties"></a>

## 🔖 Role properties

Every new `Index` note has these, in this order. Those under "Yours to edit" are for you, and rolecrawl writes the others.

`Index` shows only the four that are yours, and `website`. The board has the others, and so does the note on a device without [the board's colours](files.md#in-obsidian).

| Group | Property | Values |
|---|---|---|
| Yours to edit | `status` | The board's column |
| | `motivation` | One rough sentence on [why you want the job](applications.md#say-why-you-want-the-job). It may take several lines |
| | `dealbreaker` | Why you said no, which `./rolecrawl calibrate` counts. Called [`why_not`](upgrading.md#give-older-notes-the-clearer-properties) in older notes |
| | `applied` | The date, as `YYYY-MM-DD`, that [the watcher fills in](#the-day-in-applied). It never changes one that is there |
| The role | `company`, `role` | The company's name and the advert's title |
| | `location` | Where the work is done, such as "Hybrid, Pune, 2 days a week" or "Remote, country not stated" |
| | `advert` | The advert's link |
| | `website` | The home page of [the company's own site](#the-companys-website). Empty when nobody is sure of it |
| Pay | `pay_min`, `pay_max` | A year's pay, in your currency. "Up to" leaves out `pay_min`, "from" leaves out `pay_max`, and a day's pay both |
| | `pay_advertised` | The advert's own words, if it has any |
| | `pay_basis` | Advertised, Company's other adverts, Market rate or Unknown |
| Fit and terms | `skills`, `values`, `confidence` | High, Medium or Low. `values` says how well the employer matches your `personal_values` |
| | `employment` | Permanent full-time, Fixed-term, Contract, Part-time, Internship or Not stated |
| The advert | `closes` | The closing date, if there is one |
| | `listing` | Open or Closed |
| | `advert_changed` | The date the employer last edited it, once that has happened. Clear it when you have read the change |
| | `found` | The date the role was added |
| | `source` | The job board, or `by hand` for a role that you added |

Notes from earlier versions can have `years_asked`, `posted`, `needs_check`, `research`, `follow_up`, `contact` and `referral` as well. They stay, and the board does not show them. `tags` is yours: rolecrawl gives no new note a tag.

<a id="the-companys-website"></a>

### The company's website

`website` comes from a link in the advert, when the site's name is the company's. Otherwise the research on the company fills it in. A job board, a careers site or a page such as LinkedIn is never taken for it.

It stays empty when two sites have the company's name, or when the research is not sure. So it does for a company with a job board's name.

Type the address yourself then, or correct one that is wrong. rolecrawl never changes what is there, and never opens it.

<a id="the-run-note"></a>

## 📰 The run note

Each run writes one, such as `Runs/2026-12-23-1830.md`, named by when it started. [Daily use](daily-use.md#the-run-note) says which parts are for you to act on. Every run has the same parts, and one with nothing in it says "None".

| Part, in order | What it lists |
|---|---|
| Result | Four numbers: new roles, adverts read, those that passed your rules, and those the AI reviewed |
| Worth knowing | What needs you or is missing, as in the next table |
| New roles | Those that are now on your board |
| Turned down by the AI | Five, each with the reason. Up to 25 more are folded |
| Kept out by your rules | Roles with titles like yours that a rule dropped, with the setting behind it and your entry that matched |
| Numbers and sources | Folded: what each rule dropped, what each job board gave, and up to 25 adverts whose review failed |

### Worth knowing

Each of these is there only when it happened:

| It says | What it means |
|---|---|
| Adverts could not be reviewed, or are left for the next run | The next run tries them. One that the AI declined twice is for you to read |
| A platform was not read | Most job boards on it, such as Workable, gave no answer or refused. Their adverts are missing from this run |
| Roles could not be written | Their notes could not be saved. The next run tries them again |
| New roles have no company research | Why, and what to do about it |
| Employers changed their advert | It is about roles on your board. Read those adverts again before you apply |
| Roles you track have closed | They closed before you applied |
| New roles are only on job boards | The employer's own careers page has no such advert. Look for one before you apply |
| Adverts fit on paper but lean on gaps | They are below your `tracker_min_fit`. Add the ones you like yourself |
| Careers pages to look at yourself | Those in your `manual_check`, which rolecrawl cannot read |

"Kept out by your rules" only counts the roles that are also closed to people where you live, as no setting changes that. It leaves out roles in places that rolecrawl knows, and shows up to ten places it does not know.

---

[All guides](README.md)
