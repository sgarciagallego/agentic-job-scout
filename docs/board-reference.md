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
| Draft failed | The watcher, or `./rolecrawl draft` | The last line of the Log in `Application` says why | Red |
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

Each role is a folder in `Roles/`, named "Company, Role - Location". The location is your country, your region or Worldwide, and is left out when the advert gives none or the job's title has it. In the folder are four notes:

| Note | What is in it |
|---|---|
| `Index` | The properties, then Summary, Fit, Before you apply, Details and My notes |
| `Ad` | The advert word for word, with its link, the date and where the text was read |
| `Company` | A profile of the employer. It starts with "Quick research", or "Full research" once a draft needed more |
| `Application` | What you need to apply, then Documents and Log |

A part with nothing in it is left out, so no "Red flags" means that none were found.

### In Index

| Part | What it gives you |
|---|---|
| Summary | Up to three facts about the company |
| Fit | How you match the advert, what you lack, and what the ratings mean |
| Before you apply | Only what you have to check or do |
| Details | How the pay was worked out, the years they ask for, and when and where the advert was found |
| My notes | Yours: rolecrawl never writes there, and a draft reads it |

### In Company

Mission, Values, Culture, Benefits, What employees say, Certifications, Recent news, Red flags, Where they hire and Sources.

### In Application

A new role has nothing here until its first draft, or `./rolecrawl research`. Then it has:

| Part | What it gives you |
|---|---|
| What they want most | Four to six things, the most wanted first, each with your best evidence |
| Must-haves against the evidence | Everything else they ask for, as Strong, Partial or Gap |
| Gaps for the letter | For each gap: what is missing, what the letter can use, and an honest answer for the interview |
| Their words | The company's own phrases, each with its source |
| Who to address and tone | A name, if the advert gives one, and how formal to be |
| Reasons to want this job | Facts about the product or the team, tied to your work or your interests. Check them |
| How the letter could open | Two first paragraphs |
| Questions to ask them | For the interview |
| Documents | Every file in the folder that is not one of these notes, your own files too |
| Log | A line with the date for each research, draft and check |

The gaps are for you alone, as [the letter never names one](application-rules.md#what-the-letter-says-about-gaps). If you rename a role's folder outside Obsidian, delete the links to its old name under Documents yourself.

### What you type in a note

It is kept. When research or a draft replaces a part of `Company` or `Application`, the old text goes to **Earlier research** at the end. No draft reads that, so delete what you do not need.

After you [move a card back](applications.md#moving-a-card-back), only the parts that you changed go there, and the rest goes to the bin.

Write why you want the job in `motivation`, and anything else under My notes in `Index`. A draft reads both.

<a id="role-properties"></a>

## 🔖 Role properties

Every new `Index` note has these, in this order. Those under "Yours to edit" are for you, and rolecrawl writes the others.

| Group | Property | Values |
|---|---|---|
| Yours to edit | `status` | The board's column |
| | `motivation` | One rough sentence on [why you want the job](applications.md#say-why-you-want-the-job). It may take several lines |
| | `dealbreaker` | Why you said no, which `./rolecrawl calibrate` counts. Called [`why_not`](upgrading.md#give-older-notes-the-clearer-properties) in older notes |
| | `applied` | The date, as `YYYY-MM-DD`, that [the watcher fills in](#the-day-in-applied). It never changes one that is there |
| The role | `company`, `role` | The company's name and the advert's title |
| | `location` | Where the work is done, such as "Hybrid, Pune, 2 days a week" or "Remote, country not stated" |
| | `advert` | The advert's link |
| Pay | `pay_min`, `pay_max` | For a year, in your currency. An "up to" figure has no `pay_min`, and pay by the day has neither |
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

<a id="the-run-note"></a>

## 📰 The run note

Each run writes one, such as `Runs/2026-12-23-1830.md`, named by when it started. [Daily use](daily-use.md#the-run-note) says which parts are for you to act on. A part with nothing to say is left out.

| Part, in order | What it lists |
|---|---|
| Job boards that could not be read | The platforms, such as Workable, where most job boards could not be read. Their adverts are missing from this run |
| Adverts that were not reviewed | Up to 25 whose review failed, and how many a stopped run left. The next run tries them all |
| Roles that could not be written | Roles whose notes could not be saved. The next run tries them again |
| New roles | Those that are now on your board |
| Only on job boards | New roles with no advert on the employer's own careers page. Look for one before you apply |
| Roles whose company was not researched | Why, and what to do about it |
| Tracked adverts that changed | Roles on your board whose advert was edited. Read them again before you apply |
| Tracked roles that closed | Roles that closed before you applied |
| Borderline, not added | Roles that fit your rules, below your `tracker_min_fit`. Add the ones you like yourself |
| Check the rules | Roles with titles like yours that a rule dropped, with the setting behind it and your entry that matched |
| Check by hand | The careers pages in your `manual_check`, which rolecrawl cannot read |
| Reviewed but left out | Up to 15, each with the reason |
| Reviewed again after an edit | Adverts that changed since their last review, and the new verdict |
| The numbers | From adverts collected to roles added, and what each rule dropped |
| Sources | What each job board and feed gave, and why any were not read |

"Check the rules" only counts the roles that are also closed to people where you live, as no setting changes that. It leaves out roles in places that rolecrawl knows, and shows up to ten places it does not know.

---

[All guides](README.md)
