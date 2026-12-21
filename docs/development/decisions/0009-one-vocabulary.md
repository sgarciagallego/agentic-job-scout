<!-- Diátaxis: explanation -->
# 0009. One vocabulary across the board, the command line and the docs

## Status

Accepted, 2026-12-21

## Context

### The request

The owner asked: "Can we search what the standard name for each of these actions is across technologies, then we can map them to what our existing ones are, replace them, and link them between UI, docs and CLI."

A first pass, in pull request 89 (the Assess column, [decision 0008](0008-add-an-advert-by-hand.md)), made unreleased names agree with released ones. The card's checkbox became "Generate when added", to match `--generate` and the Generate column, and an advert's address became its "link" everywhere. It added the table "The board and the command line" in [Reference](../../reference.md) (added by pull request 89) and the test `OneNameForEachAction` in `tests/test_documentation.py`. That pass asked whether names agree with each other. This note asks the question before it: are they the names a user expects from the other tools they use?

### What counts as released

The last release is v4.3.6. Anything absent there is unreleased and free to change: the `add` command and all its options and result words, the statuses Assess, Assessing, Assess failed and Added, the stub card's properties (`generate`, `assess_problem`, `added`), the labels "Advert link" and "Generate when added" on the card, and the alerts about assessing.

[Releases and CI](../releases-and-ci.md#versions) sets the cost of the rest: "A major version means you have to do something". Change a format behind a deprecation in a minor release where possible, and gather breaking changes into one major release. 5.0.0 is already planned, with the held output-stream change and the Shortlisted rename (decision 0008, section 8).

Three kinds of released name cost different amounts:

| Kind | Stored where | Cost of a rename |
|---|---|---|
| A status or property key | Every role note, in `Roles/` and `Archive/`, and any view a user made | Breaking: `init` rewrites the notes after a backup, in a major release |
| A command or option | Users' scripts, timers and habits | Breaking, but an alias can carry it: the new name now, the old one working and saying it is deprecated, removed in the major release |
| A label, a view name, help text, a message | Only the base file (rewritten by `rolecrawl tracker` or `init`'s offer) and the code | Not breaking: any minor release |

### The inventory

Every action and thing a user can name, where each appears, and whether it is released (R) or unreleased (U). Rows marked **two names** or **one name, two things** matter most.

**Commands and options**

| Concept | Command line | Board | Docs and messages | Released |
|---|---|---|---|---|
| First setup, and moving old data | `init`, `--defaults` | | "Set up" | R |
| A full run now | `run`, `--dry-run`, `--no-review`, `--from FILE`, `--limit`, `--discover`, `--no-discover` | | "a run" | R |
| Add one advert you found | `add LINK…`, `--text FILE`, `--company NAME`, `--dry-run`, `-` | The plus on Assess | "Add an advert", "by hand" | U |
| Draft it once added | `add --generate` | "Generate when added" (`generate`) | | U |
| Run on a timer | `schedule`, `--show`, `--off` | | "the schedule" | R |
| Find new companies | `discover`, `--dry-run` | | Stage 0, Discover | R |
| Download adverts only | `collect` ("download today's listings") | | Stage 1, Collect | R |
| Deep company research | `research "Acme"` | | "Company research" | R |
| Draft the CV and letter | `draft "Acme"` | **Generate** column, then Drafting, Draft failed | "Drafting" | R (**two names**) |
| Act on card moves | `watch`, `--runs`, `--once` | | "the watcher" | R |
| Bring back an archived role | `restore "Acme"` | Not on the board | "brings it back" | R |
| Check an application | `check "Acme"` | | Stage 8 in the code tree; "Stage 7, check" in `check_docs.py`'s docstring | R |
| The claim check alone | `claims "Acme"` | | "the claim check" | R |
| Calibration report | `calibrate` | | `Calibration.md` | R |
| Rewrite the board's files | `tracker` | | "the tracker" | R |
| One-file notes into folders | `migrate`, `--apply` (preview without it) | | | R |
| A preview that changes nothing | `--dry-run` (`run`, `discover`, `add`), `--apply` absent (`migrate`), `--show` (`schedule`) | | | R, U for `add` (**two forms**) |

**Statuses and folders**, in board order: Assess (U), Assessing (U), Assess failed (U), Shortlisted, Generate, Drafting, Draft failed, Ready to apply, Applied, Interviewing, Offer, Rejected, Not applying (all R), and the stub's end status Added (U), which is no column. Not applying moves the folder to `Archive/` (R); the docs call that archiving and `restore` undoes it.

**The tracker.** The base file is `Job search tracker.base`. Its views are Pipeline (the kanban), Open roles, Applied, Follow up and All roles (R). The docs call the whole "the tracker" (44 times) and "the board" (52), and the settings `tracker_folder` and `tracker_min_fit` say tracker. "Board" also means a job site, "job board" (78 times). **One name, two things**: "board". "Pipeline" is also the whole process ("How the pipeline works", "Set by: pipeline"): **one name, two things**, though close in meaning.

**Card fields and role properties** (`PROPERTIES` in `publish.py`, labels in `COLUMN_NAMES` in `tracker.py`, all R unless marked):

| Property | Label(s) | Note |
|---|---|---|
| `company`, `role` | "Role" (a formula) | |
| `advert` | "Advert link" on the card (U); the formula `advert_link` is "Advert" in tables, showing "Open advert" | **Two labels** for one link |
| `listing` | "Listing" (Open or Closed) | A second word for the advert |
| `closes` | "Due" (a formula) on the card and in Open roles; the property's own label, "Closes", is in no view. The pill reads "Closes 14 Jan" or "Closed 3 Jan" | **Two labels** for one date. "Closed" is also a value of `listing`: **one name, two things** |
| `skills`, `values` | "Skills", "Values"; "Skills (edit)", "Values (edit)" | "Values" is also the `Company` note's section and the `personal_values` setting: **one name, three things**, though linked (the rating is of the employer's values against yours) |
| `status` | "Status", "Status (edit)" | `Status.md`, "the status note", is a different thing: when the last run finished and what the watcher is doing |
| `needs_check`, `advert_changed` | "Needs a look", "Advert changed on"; under "To check" their pills read "Needs a look" and "Advert changed" | `advert_changed` has **two labels**. "check" also names the `check` command and the run note's "Check the rules" |
| `follow_up` | "Follow up on"; the formula is "Follow up" | Two things, two labels: fine |
| `pay_min`, `pay_max`, `pay_basis`, `pay_advertised` | "Pay", "Pay based on", "Advertised pay" | |
| `location`, `employment`, `found`, `posted`, `applied`, `contact`, `referral`, `years_asked`, `confidence`, `why_not`, `research`, `source`, `tags` | Their own words | `source` is `by hand` for an added role (U) |
| `generate`, `assess_problem`, `added` (stub only, U) | "Generate when added"; the others unlabelled | |

**Pipeline stages**: the README's table has 0 Discover, 1 Collect, 2 Gate, 3 Review, 4 Pay, 5 Publish, 6 Choose (you), 7 Draft, 8 Check and 9 Submit (you: "move the card to Applied"); how-it-works has headings for 0 to 5, then Company research, The watcher and Drafting. `check_docs.py`'s docstring calls the check "Stage 7". The board's Assess runs Review, Pay and light research for one advert: a third word beside "review" and "add" for the same work, and the settings `max_reviews_per_run` and `review_model` keep "review" for Claude's part of it.

**Role notes**: each role folder holds `Index`, `Ad`, `Company` and `Application` (R). `Company` the note sits beside the `company` property and "Company research"; `Index` gets "Added by hand" in "Before you apply" for a role you added (U). Spent stub cards stay in `Roles/` at Added.

**Other words a user reads**: "Borderline" in the run note, for Medium roles; "the shared files" and the lock (how-it-works, "Shared files and the lock", and a busy-lock message); "Choose" and "Submit", the two stages that are yours. The help of `watch` (`cli.py`, `watch.py`'s docstring, `schedule.py`) names only Generate and Not applying, while reference says "assess for Assess".

**Result words** of `add` (U): `added`, `tracked`, `would add`, `failed`, `skipped`. `tracked` means "the tracker had it already", but reads as "now tracked".

**Alerts**: "the run stopped", "a draft needs you", "drafting is waiting" (R; now sent by `watch.wait_for_claude`, which pauses drafting and assessing together, and echoed as "Drafting is waiting:" in `Status.md`: **one name, two things**), "assessing is waiting" (U), "an advert could not be assessed" (U), "a card is being skipped" (R).

**Nouns**: advert (docs, 271 uses), listing (the code and the help of `collect` and `run`: "today's listings", "listings saved by an earlier run", "review at most this many listings"), posting (code, JobPosting markup), job (rare), role (the job itself), the `Ad` note (R), company, card, stub card (U, docs headings "Stub cards"), link (settled by the first pass), vault (Obsidian's word), evidence (`Evidence.md`, `evidence_file`), run, watcher. **Two names**: advert and listing for one thing.

### What established tools call each thing

Every source below was fetched on 2026-12-21, except Teal's pages, which refused (marked where used). The readable forms are in [Sources](../sources.md#naming). Quotes are the sources' words.

**Command-line guidance.**

- clig.dev: "Be consistent with the verbs you use across different types of objects." "If another commonly used command uses a flag name, it's best to follow that existing pattern." Its standard flags include "`-n`, `--dry-run`: Do not run the command, but describe the changes that would occur", `-f, --force`, `-q, --quiet`, `--json`. On aliases: "they should be explicit and remain stable". On deprecation: "when they pass the flag you're looking to deprecate, tell them it's going to change soon. Make sure there's a way they can modify their usage today to make it future-proof, and tell them how to do it", and "Keep changes additive where you can."
- PowerShell's approved verbs, a curated dictionary: Add "Adds a resource to a container"; New "Creates a resource", with **Generate** among the "synonyms to avoid"; "Use the `New` verb to create a new resource. Use the `Add` to add something to an existing container". Test "Verifies the operation or consistency of a resource", avoiding Verify. Watch "Continually inspects or monitors a resource for changes." The verb for preparing a resource, `Initialize`, avoids **Init** and **Setup**. Restore "Sets a resource to a predefined state". There is no Archive, Assess, Review, Check or Schedule verb.
- GNU's option table: `--dry-run` is "'-n' in make"; `--force` "'-f' in cp, ln, mv, and rm"; `--quiet` "Used in many programs to inhibit the usual output." No `--generate` or `--check`.
- Heroku's CLI style guide: "Generally topics are plural nouns and commands are verbs."
- POSIX's utility guidelines cover syntax only ("Utility names should be between two and nine characters"), not words.

**Command-line practice.**

| Action | What most tools say | Standard? |
|---|---|---|
| First setup | `init`: git, npm, terraform, cargo, docker | Clear standard |
| Run once | `run`: npm, cargo, docker, kubectl, gh | Clear standard |
| Preview, change nothing | `--dry-run` / `-n`: git add, npm, brew, cargo add, helm, kubectl, compose, gh, systemctl, apt-get, make. terraform splits it into `plan` and `apply` | Clear standard |
| Watch for changes | `watch` / `--watch`: kubectl get, docker compose, gh run, cargo-watch | Clear standard |
| Add to a collection | `add` where the thing goes into an existing container (git add "Add file contents to the index", cargo add); `create` for a new object (gh, docker, kubectl) | Majority, split by meaning |
| Check | `check`: cargo check "Check the current package", dnf check, ansible `--check`; terraform `validate`; brew and npm `doctor` for the setup | Majority for `check` |
| Archive and bring back | gh `repo archive` / `unarchive`; git `restore` "Restore working tree files" is about files, and git `archive` means a tarball | Split |
| Generate | `generate` in scaffolders (ng, rails) and openssl `gen*`; cargo `doc` ("Build"), terraform `output` elsewhere | No standard |
| Run on a schedule | No `schedule` verb in any tool checked: systemctl `enable`, brew services `start`, `kubectl create cronjob --schedule` | No standard |
| Migrate data | `migrate`: rails, django, brew; alembic `upgrade` | Majority |

**Board and status guidance.**

- GOV.UK's tag component: "Use adjectives (descriptive words) and not verbs (action words) for the names of your tags." "Using a verb might make a user think that clicking on them will do something." Its task-list statuses are "Completed", "Incomplete", "Not yet started", "In progress", "Cannot start yet", "There is a problem"; custom ones use "adjectives rather than verbs".
- Atlassian's lozenge examples: "On track", "In progress", "Completed", "Blocked". Its grammar page: "Past tense can be used to communicate a completed action", as "Upload failed", and "Avoid gerunds (the 'ing' form of verbs) in UI copy." Apple's one example of an "-ing" label is a button while its action runs ("Checking out…").
- Jira keeps states and actions apart: "A status represents the state of an issue at a specific point in your workflow"; "A transition is a link between two statuses"; its example transition is a verb, "Start Progress". Dropping a card on a column performs the transition. Its default statuses are To Do, In Progress, Done.
- Automation fires on a state column, not a column named as a command: Trello's example is "when a card is moved into list "Done", archive the card"; GitHub Projects can "automatically set the status to Todo when an item is added". The Kanban Guide prescribes no names. No board found names a column as an instruction to the tool.

**Job trackers and applicant tracking systems.**

| Tool | Stages | Adding | Leaving |
|---|---|---|---|
| Huntr | Wishlist, Applied, Interview, Offer, Rejected | "Save to Board"; "Job Clipper" | |
| Simplify | Saved, Applied, … | "Use **Saved** for an unsubmitted job" | Archive, "Restore application" |
| Careerflow | Saved, Applied, Interviewing, Offer, Rejected | | |
| LinkedIn | A "Saved" tab | "the Save button" | Archived jobs |
| Indeed | Saved, Applied, … | Saving a job | Archived (named in article titles) |
| Teal | Bookmarked, Applying, Applied, … (search snippets only: not verified) | "Save Job" (not verified) | |
| Greenhouse | Application statuses "One of: active, rejected, hired, converted."; actions Reject, Unreject, Advance, Hire; "job" against "job post" | | Reject |
| Lever | Milestones lead, applicant, screen, onsite, offer | | Archive with a reason, unarchive |

So: Applied, Offer and Rejected are a clear standard, Interview and Interviewing are split, the first column is split between Saved (most), Wishlist and Bookmarked, and the act of adding is "save" in Huntr, Simplify, LinkedIn and Indeed (and Teal, unverified). Not pursuing a job is "Archive" in most trackers; Simplify brings it back with "Restore application", Lever with "unarchive". No tracker found has a column for "the tool is working on this card".

**Labels.** Every system found uses sentence case ("Always use sentence case", GOV.UK; Microsoft; Atlassian; Material on Android), Apple's title case excepted. Buttons start with a verb: "describing the action it performs" (GOV.UK), "Start with the verb and specify what is being acted on" (Atlassian). A checkbox is a statement: "Word the checkbox label as a statement that the check mark makes true" and "the check box is for status and the toggle switch is for action" (Microsoft); "describe the state the toggle controls" (Apple). Material's own site renders in JavaScript and could not be read; its Android pages were used.

**Nouns.** schema.org's JobPosting is "A listing that describes a job opening in a certain organization", and Google says "The title of the job (not the title of the posting)". GOV.UK says "job advert" ("When you're happy with your job advert…") and "vacancies"; Reed says "job advert", Totaljobs "job ad". Greenhouse separates "the job post" from "the job itself", and calls its hosted pages a "Job Board"; Huntr calls its kanban a "Job Board" too, which is the same ambiguity this project has.

**A UI and a CLI for the same actions.**

| Product | UI | CLI | Match |
|---|---|---|---|
| GitHub | "Archive this repository", "Close issue" | `gh repo archive`, `gh issue close` | Same verb |
| GitHub | "New issue", "Submit new issue" | `gh issue create` | Different verbs |
| GitHub | "Ready for review", "Draft Pull Request" | `gh pr ready`, `gh pr create --draft` | Same word, as a button in one and a flag in the other |
| Docker Desktop | Resume, Delete | `unpause`, `rm` | Two differ |
| Google Cloud | "Create an instance" | `gcloud compute instances create` | Identical |
| AWS | "Launch instance" | `aws ec2 run-instances` ("Launches…") | Help agrees, command differs |

GitHub links the two in its docs: "You can also mark a pull request as ready for review using the GitHub CLI. See `gh pr ready`." The products that match most closely use one verb for one action; none is perfect.

### Where the principles pull against each other

- **Standard against cost.** "Generate" is a weak name (PowerShell lists it as a synonym to avoid; the project's own command is `draft`), but it is stored in notes.
- **Tracker words against command-line words.** Trackers say "save" for adding a job; command-line tools say `add` for putting a thing into a collection and keep "save" for files. A user meets both.
- **A column the user drops a card into is a request to the tool.** Jira handles that by naming the status, not the action: dropping is the transition. The project's Assess and Generate name the action.
- **Released wins over unreleased** (the first pass's rule) against **standard wins over own**. Where they disagree, this note follows the standard for unreleased names and weighs the cost for released ones.

## Decision

### The owner's decisions

On 2026-12-21 the owner accepted every recommendation in this note as written: "I accept all of the suggestions as this is the industry terminology, and I prefer to go with the grain in this area, as it will be an easier learning curve." The planned change is issue #91. So these are decisions, not recommendations:

- **Adding.** The columns are To add, Adding and Add failed, ending at Added, which is no column. The command stays `add`. `assess_problem` becomes `why_failed`.
- **Drafting.** The option is `--draft`, not `--then-draft`, with the misreading set out under The Generate family accepted as a known cost. The property is `draft_when_added` and the label "Draft when added".
- **Words a user reads.** The result word `tracked` becomes `already tracked`. "Stub card" becomes "a card you add" in user-facing text. The alerts become "drafting and adding are waiting", "adding is waiting" and "an advert could not be added".
- **Before pull request 89 merges.** Everything above is unreleased, so it is renamed there, as The two lists says.
- **Shortlisted stays.** The planned rename to Shortlist is dropped. This withdraws pull request G of [decision 0008](0008-add-an-advert-by-hand.md) and the rename in its section 8.
- **In the next major release (5.0.0).** Generate becomes To draft. `init` rewrites the notes after a backup, and every other command stops until it is done.
- **`claims` becomes `check --claims`.** `claims` stays as a deprecated alias from a minor release until that major release.
- **In a minor release.** The card relabels ("Advert link", "Closes", "Advert") go in one.
- **Kept.** Everything this note recommends keeping is kept, and everything under "Do not rename" stays as it is.
- **Linking the names.** The names table in the code is to be built, in its own pull request after pull request 89. The board file, the help, the messages and the reference table are built from it or tested against it.

### The recommendations as written

We will name each concept once, with the standard name where the evidence gives one, as in the table below. Recommendations: **Keep**; **Rename now** (unreleased, in pull request 89 before it merges); **Relabel in a minor release** (released but stored nowhere a user's data depends on); **Rename in 5.0.0** (breaking); **Split**; or **Do not rename**, where the cost outweighs what it buys.

### The mapping

| Concept | Standard (strength) | Current names | Rel. | Recommendation |
|---|---|---|---|---|
| Add one advert, the command | `add`, into a collection (majority) | `add` | U | Keep |
| The column you add a card to | A queue named as a state, as "To Do" (Jira) and "Todo" (GitHub Projects); trackers' first column is "Saved" (majority). GOV.UK asks for adjectives, which "To add" meets only in part | Assess | U | Rename now: **To add** |
| Being worked on | "In progress" (clear). Atlassian says to avoid "-ing" forms; Apple's one example uses one while an action runs | Assessing | U | Rename now: **Adding**, to match the released Drafting |
| It could not be done | Past tense of a finished action, "Upload failed" (Atlassian) | Assess failed | U | Rename now: **Add failed** |
| Done, off the board | Past participle (clear) | Added | U | Keep |
| Why it failed | | `assess_problem` | U | Rename now: **`why_failed`**, beside the released `why_not` |
| Draft the role, the action | No standard for "generate" (PowerShell: avoid); the project's command is `draft` | `draft`; Drafting; Draft failed; **Generate**; `--generate`; "Generate when added" | R / U | One verb, **draft**. Rename now `--generate` to **`--draft`**, the property `generate` to **`draft_when_added`**, the label to **"Draft when added"**. Rename in 5.0.0 the column Generate to **To draft** |
| Advert's link | "link" (settled) | `advert`, "Advert link", "Advert" (table), "Open advert" | R / U | Relabel in a minor release: the table column "Advert" to **"Advert link"** |
| Closing date | No standard found | "Due" (card and Open roles), "Closes" (the property's label, in no view), `closes` | R | Relabel in a minor release: one label, **"Closes"**, for both |
| Open or closed | | `listing`, "Listing" | R | Relabel "Listing" to **"Advert"** in a minor release; do not rename the key |
| Result: written | Past participle | `added` | U | Keep |
| Result: already there | No standard | `tracked` | U | Rename now: **`already tracked`** |
| Results: preview, failure, not tried | | `would add`, `failed`, `skipped` | U | Keep |
| Preview flag | `--dry-run` (clear) | `--dry-run`; `migrate` previews without `--apply`; `schedule --show` | R | Keep `--dry-run`. Do not rename `migrate --apply`: it changes notes, so preview first is the safe default, as terraform's `plan` and `apply` |
| Setup | `init` (clear) | `init` | R | Keep |
| Run once | `run` (clear) | `run` | R | Keep |
| Watch | `watch` (clear) | `watch`, "the watcher" | R | Keep |
| Schedule | No standard | `schedule --show --off` | R | Keep: plain, and matches `run_days` and `run_times` |
| Check | `check` (majority) | `check`, `claims` | R | Keep `check`. Rename `claims` to **`check --claims`**: alias now, removed in 5.0.0 |
| Not pursuing | "Archive" (majority of trackers); a state for the column | Not applying | R | Keep: a state, and it is the user's decision where Rejected is the employer's |
| Where it goes, and back | Archive (most trackers); Restore (Simplify, GitHub Projects); Lever says unarchive | `Archive/`, archiving, `restore` | R | Keep |
| A new role that fits | Past participle (clear); trackers "Saved" | Shortlisted, planned Shortlist | R | Keep **Shortlisted**; do not rename to Shortlist |
| Statuses after applying | Applied, Offer, Rejected (clear); Interviewing (split) | the same | R | Keep |
| Ready to apply, Drafting, Draft failed | State, "-ing", past tense | the same | R | Keep |
| The whole kanban and its views | "job tracker" (Simplify, Careerflow) | "the tracker", "the board", `tracker`, `Job search tracker.base` | R | Keep "the tracker" for the whole, "the board" for its Pipeline view only. Do not rename the command |
| A site listing jobs | "job board" (Greenhouse; Huntr uses the same words for its kanban) | "job board" | R | Split: always "job board", never bare "board" |
| The process | | "the pipeline", Pipeline view | R | Keep; say "the Pipeline view" when the view is meant |
| The advert | "job advert" in British usage (GOV.UK, Reed); "job posting" in schema.org and Google | advert, listing, posting, `Ad` | R | Keep "advert". Reword "listing" to "advert" in the help of `collect` and `run` (any release). Do not rename the `Ad` note |
| The job itself | "job" against "job post" (Greenhouse) | role | R | Keep |
| A card made with the plus | No standard; the act is "save" in trackers | stub card | U | Rename now in user-facing text: **"a card you add"**, heading "Cards you add". Code may keep `stub` |
| The stages | | Discover, Collect, Gate, Review, Pay, Publish, Choose, Draft, Check, Submit | R | Keep. Fix `check_docs.py`'s "Stage 7" to the README's stage 8 |
| Waiting alerts | | "drafting is waiting" (Claude out of reach: both pause), "assessing is waiting" (a check before work: adding only) | R / U | Rename now, as two alerts for the two causes: **"drafting and adding are waiting"** when Claude is out of reach, also in `Status.md`; **"adding is waiting"** for a check |
| Failure alert | | "an advert could not be assessed" | U | Rename now: **"an advert could not be added"** |
| Card checkbox wording | A statement the tick makes true (Microsoft, Apple) | "Generate when added" | U | "Draft when added" meets it |
| Settings with "tracker" | | `tracker_folder`, `tracker_min_fit` | R | Keep: they match "the tracker" |

### Assess, against `add`

The owner is deciding between the column trio Assess, Assessing, Assess failed (ending at Added) and the command `add`.

- **Add, Adding, Add failed.** Matches the command, the end status Added and the result word `added`. But "Add" alone is a verb as a status, which GOV.UK warns "might make a user think that clicking on them will do something", and the column already has a plus that does exactly that.
- **Keep Assess with `add`.** Two verbs for one action, and a third beside "review", which the docs use for Claude's stage. No tracker or board found says "assess" for this.
- **Rename the command to `assess`.** Breaks the command-line standard: `add` is what git and cargo say for putting a thing into a collection, and the result is a role added to the tracker.
- **What the research suggests: To add, Adding, Add failed, Added.** "To add" is the form of Jira's and GitHub's "To do": a state, a queue the card waits in, and the plus on it reads as "add one". It keeps one verb, add, from the plus to the result word, and matches Drafting and Draft failed in shape. Trackers would call the column "Saved", but here a card in it is not yet saved as a role, and "Saved" beside Shortlisted would read as two words for one state.

**I would choose To add, Adding, Add failed, with Added.** It is unreleased, so it costs nothing now, and it is the only option that is both one verb across the two routes and named for where the card is, in the "To Do" form. It meets GOV.UK's adjective rule only in part, and "Adding" goes against Atlassian's advice on "-ing" forms; it is kept to match the released Drafting.

### The Generate family

The action is drafting. The command is `draft`, the statuses are Drafting and Draft failed, the alert is "a draft needs you". Only the Generate column, and the unreleased `--generate` and its label, say generate. PowerShell lists Generate as a synonym to avoid, and command-line tools split on it. GitHub's `gh pr create --draft` is "draft" as a flag on a create command, but there it means "Mark pull request as a draft", a state of the thing created. So `add --draft` can be read as "add it as a draft". The help ("add each role at Generate, so the watcher drafts it") and the label "Draft when added" carry the meaning. `--then-draft` was the plain alternative; the owner chose `--draft` and accepted this misreading as a known cost (2026-12-21).

- **Now:** `--generate` becomes `--draft`, the label "Draft when added", and the property `generate` becomes `draft_when_added`, not `draft`. `rolecrawl tracker` writes each property's type into `.obsidian/types.json` for the whole vault, and a user may already have a `draft` property of their own, typed otherwise: the specific key leaves it alone. The test `test_an_option_named_after_a_column_matches_it` then matches no column, before and after 5.0.0 ("Draft" is not "To draft"), so it should be replaced by the `names.py` test below.
- **In 5.0.0:** Generate becomes **To draft**, through the same `init` rewrite planned for Shortlisted: backup, ask, then `set_status(..., only_from="Generate")`. Worth it: cards rest at Generate only until the watcher picks them up, so few notes change, and the board then has one shape for both queues, "To add" and "To draft".
- **Cost of the interim:** until 5.0.0, the card says "Draft when added" and the role lands in a column called Generate. The board-and-command-line table says so in one row.

### The released family the first pass flagged

- **Not applying, `Archive/`, `restore`.** Keep all three. Trackers archive and restore; this tool does the same, under those words, with a state-named column.
- **`check` and `claims`.** `check` is the majority word. `claims` is a noun among verbs (Heroku: "commands are verbs") for a part of what `check` does. Add `check --claims` now; `claims` keeps working, printing on stderr that it is deprecated and what to type instead (clig.dev); 5.0.0 removes it. Worth it only because the alias costs the user nothing; if 5.0.0 is crowded, keep `claims`.
- **`tracker` against "the board".** Keep both, each for one thing: the tracker is the whole (file, folder, settings, command), the board is its Pipeline view. Renaming the command buys little.
- **Shortlisted against Shortlist.** The evidence says keep Shortlisted. Status guides ask for adjectives or past participles ("Completed"), and the board's other user-facing states are participles (Applied, Rejected). "Shortlist" is a noun or a verb, which GOV.UK warns reads as a button. This contradicts decision 0008, section 8, which the owner settled; it is the owner's call to reopen. If kept, 5.0.0 loses pull request G of decision 0008 and keeps the Generate rename.
- **"Board" meaning two things.** "Job board" always takes "job"; "the board" is the kanban. A test can hold the docs to it (Part 4 below).

### The two lists

**Rename now, in pull request 89, before it merges:**

| From | To | Where |
|---|---|---|
| Assess, Assessing, Assess failed | To add, Adding, Add failed | `tracker.STATUSES` and its comments; `roles.ASSESS`, `ASSESSING`, `ASSESS_FAILED`; `templates/job-tracker.css` (`.jt-s-to-add`, `.jt-s-adding`, `.jt-s-add-failed`); `watch.py` messages, log lines and help; `add.py`; `init.py`; README (daily use, the statuses line); `docs/reference.md` (statuses, the watcher's table, the board and the command line, cards you add, alerts); `docs/operations.md` (both how-tos, Fixing it); `docs/how-it-works.md`; `docs/deployment.md`; the threat model; tests in `test_add.py`, `test_draft.py`, `test_roles.py`, `test_tracker.py`, `test_watch.py`; an amendment to decision 0008 |
| `assess_problem` | `why_failed` | `roles.py`, `tracker.py`, `watch.py`, reference, operations, how-it-works, `test_watch.py` |
| `--generate`, `generate`, "Generate when added" | `--draft`, `draft_when_added`, "Draft when added" | `add.py` (option, `BOARD_FIELDS`, help, examples), `tracker.py` (`COLUMN_NAMES`, `CARD`, `PROPERTY_TYPES`), `watch.py`, `roles.py`, `init.py` (its message that it "makes generate a checkbox property"), `publish.py`'s docstring, reference (commands, stub properties, the board, the table, the `types.json` row under Where your files live), operations, how-it-works, `test_add.py`, `test_draft.py`, `test_tracker.py`, `test_watch.py` |
| `tracked` | `already tracked` | `add.TRACKED`, reference (the outcome table, the exit-code line, the board and the command line), operations, how-it-works, `test_add.py` |
| "an advert could not be assessed", "assessing is waiting", "drafting is waiting" when both wait | "an advert could not be added", "adding is waiting", "drafting and adding are waiting" | `watch.py`, `publish.write_watcher_status` ("Drafting is waiting:" in `Status.md`), reference's alerts, operations, how-it-works, the threat model, `test_watch.py` |
| "stub card" in user-facing text | "a card you add"; heading "Cards you add" | reference (the heading and links to `#stub-cards`, the `watch` row, the files row), how-it-works, the threat model, the watcher's log line "cannot act on the stub card" |
| `watch`'s help, naming only Generate and Not applying | add "add for To add" | `cli.py`'s `COMMANDS`, `watch.py`'s docstring, `schedule.py` |

**Relabel in a minor release** (no data changes; `rolecrawl tracker` or `init`'s offer rewrites the base): "Advert" to "Advert link" in the tables, "Due" to "Closes", "Listing" to "Advert"; "listing" to "advert" in the help of `collect` and `run`; `check_docs.py`'s stage number.

**Rename in 5.0.0:**

| Change | What breaks | Route | Worth it? |
|---|---|---|---|
| Generate to To draft | Notes at Generate; a user's view filtering on it | `init` rewrites after a backup, with the Shortlisted pass it replaces; other commands stop until done | Yes, cheaply: few notes rest at Generate |
| `claims` to `check --claims` | Scripts calling `claims` | `check --claims` added in the next minor release; `claims` works with a deprecation warning; removed in 5.0.0 | Yes, as the alias is free; drop if 5.0.0 is crowded |
| Shortlisted to Shortlist | Every note at Shortlisted, and views | As planned in 0008 | **No**: the evidence favours Shortlisted |

**Do not rename:** the `listing` and `closes` keys, the `Ad` note, the `tracker` command, `migrate --apply`, `schedule`, Not applying, the `tracker_*` settings, the Pipeline view. Each costs a breaking change, or a rewrite of every role folder, for a word that is already clear.

### Linking the names

**One table in the code.** A module `names.py` holds each concept once: its status, property key, label, command, option, result word and alert, and any retired name with the version it goes. `tracker.STATUSES`, `COLUMN_NAMES`, `roles`' status constants, `add.BOARD_FIELDS` and the CSS class names read from it, so a rename is one edit.

**One page in the docs.** The table "The board and the command line" in [Reference](../../reference.md) becomes "Names", a section of that reference page (Diátaxis kind: reference), not a new page. `scripts/build_reference.py` writes it from `names.py`, as it writes the settings template, and a test compares the two.

**What `OneNameForEachAction` would cover:**

- every option of every command, not only `add`, has a row or is marked as command-line only;
- every status, label, result word and alert in `names.py` appears in reference in that form;
- no retired name appears in the README, `docs/` (decisions and the changelog excepted), `--help` or any message, unless beside "deprecated";
- the CSS classes are the statuses, lower case with hyphens;
- "board" in the docs is "job board" or the kanban, never a bare "board" meaning a job site (a word list of the job-site sentences is enough).

**A deprecated alias**, shown as clig.dev asks: in `rolecrawl` alone it is left off the command list; `rolecrawl claims --help` starts with "Deprecated: use `rolecrawl check --claims`. Removed in 5.0.0."; each use prints the same on stderr, through `ui.warn`, and still works. Reference lists it in a "Deprecated" table with its replacement and the version that removes it. The `feat` commit that adds the alias says so, so release-please puts it in the changelog.

## Consequences

- One verb for adding (add, To add, Adding, Add failed, Added, `added`) and, after 5.0.0, one for drafting (draft, To draft, Drafting, Draft failed, `--draft`, "Draft when added"). A user who learns one route finds the other.
- Status names follow the published guidance: states, not instructions. The plus on "To add" is the only button.
- Pull request 89 grows by the "rename now" list. It costs no user anything, as none of it is released. Decision 0008 needs an amendment for the new names.
- Until 5.0.0, "Draft when added" lands a role in Generate. The names table says so.
- In 5.0.0, users run `rolecrawl init`, which rewrites notes at Generate after a backup. Scripts calling `claims` must call `check --claims`; they get a warning for a whole minor-release cycle first.
- Dropping the Shortlist rename reverses the owner's earlier decision in 0008 and shrinks 5.0.0. Pull request G of 0008 is withdrawn.
- Relabels in a minor release reach a user only when they run `rolecrawl tracker` or accept `init`'s offer.
- A `names.py` and a generated reference section are new code and a new test. They come in their own pull request after pull request 89, an Ask change that cites this note.
- Teal's stage names came only from search snippets, and Material's site could not be read. Neither decides any row.
