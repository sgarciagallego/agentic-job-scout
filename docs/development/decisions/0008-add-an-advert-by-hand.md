<!-- Diátaxis: explanation -->
# 0008. Add an advert by hand

## Status

Accepted, 2026-12-21

## Context

A run finds only what its sources list. The user also finds adverts themselves: a friend's link, a company page, a feed the tool does not read. Today the only way in is to make a role's notes by hand, which skips the review, the pay, the research and the tracker's properties. Calibration treats such a note as "added by hand" only because its `source` is empty (`calibrate.report`). The planned change is issue #75.

### What the owner has settled

- A new first column, **Assess**, with **Assessing** while the tool works and **Assess failed** when it cannot finish. These mirror Generate, Drafting and Draft failed. Moving a failed card back to Assess tries again.
- The user adds an advert from the board (the plus on Assess, then the address) or with `rolecrawl add <url>…`. Both do the same work.
- A hand-added advert goes through fetch, the gate's rules, review, pay and light research, then appears under Shortlisted as an ordinary role. It is **always published**. Where a run would have dropped it, the note says which rule or threshold it would have failed.
- A `generate` checkbox on the card, and `--generate` on the command, sends the role straight to Generate once assessed.
- When the page cannot be fetched, the user pastes the advert's text into the card's body, or gives `--text FILE`.
- The advert's company is added to the companies list through `common.add_companies`, so later runs read its board.
- "Shortlisted" is renamed "Shortlist". The owner later set when: in 5.0.0, through `init` (section 8).
- The command follows clig.dev, and both routes are documented step by step.

### What a test in a throwaway vault established

On 2026-12-21, on Obsidian 1.15.1, the owner tested the Bases board. Obsidian's help does not cover any of this, so these are test results, not documented behaviour:

| Observed | Consequence |
|---|---|
| The plus on a Kanban column creates `<tracker>/Roles/Untitled.md`, then `Untitled 1.md`, in the folder the base's `file.inFolder(...)` filter names | A stub sits in `Roles/` beside the role folders |
| Its front matter is `status: <the column>` plus an empty key for each plain note property the view shows. With `advert` and `generate` in the Pipeline view's `order`, both came empty | The card asks for exactly what the tool reads |
| A popover opens with the title selected and the body editable | The title is free text; the body can hold pasted text |
| The card shows only if the filter admits it. `or: [file.basename == "Index", note.status == "Assess"]` inside the existing `and` worked | The base's filter must change |
| The card heading shows ", " because `formula.role` joins an empty company and role | `formula.role` needs a fallback |
| An empty column shows when `groupOrder` lists it | Assess shows before anything is in it |
| A URL typed as the title is an invalid file name | The title is the company's name; the address goes in `advert` |

The mobile app was not tested. Obsidian's Bases syntax page says `groupOrder` "specifies the order and visibility of groups" ([Bases syntax](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Bases%20syntax.md)). So a status missing from `groupOrder` may not show as a column.

### What the code does today

- **Fetching.** `common.get` allows only http and https (`is_web`), follows robots.txt (`allowed`) and paces requests (`wait_turn`). It opens with `urllib.request.urlopen`, whose default opener follows redirects and honours proxy variables. Nothing checks the address a host resolves to, before or after a redirect. `_robots_for` opens with `urlopen` too. `direct.status` has its own opener that follows no redirect, because there a redirect means "no such company" (`unread_platform`).
- **Readers.** `collect.READERS` maps twelve ATS names to a reader that returns a whole board. `collect.job()` builds the shared listing shape. `collect.job_postings` and `collect.posting_job` read schema.org JobPosting markup, and `collect.careers_page` reads a careers page with it. `_smartrecruiters` and `_workday` fetch details only for titles that pass `collect.title_ok`, so a title outside your `job_titles` is never returned by them.
- **Board addresses.** `direct.ats_of` maps an advert's address to `{ats, slug}` through `liveness.BOARD`. That table covers Ashby, Greenhouse, Lever, Workable, Recruitee, Pinpoint, Personio, HiBob and Workday. It has no SmartRecruiters, Teamtailor or Breezy pattern, and no Greenhouse board embedded on an employer's site. `liveness.job_ids` finds UUIDs, numbers of six digits or more, and Workable's `/j/` codes.
- **Duplicates.** `gate.gate` drops a listing whose address or `common.key` is in `seen.json` (unless edited) or in `publish.known_roles`. `known_roles` holds each Index note's `advert` and the key of its `company` and `role`, archived roles included. `key` normalises company and title. A crawled listing's `co` is often the board's slug, while a note's `company` is Claude's `company_name`, so keys can differ for the same role. The address is the reliable match.
- **The gate.** `gate.drop_reason` returns the first rule broken. It sets `off_stack` and `years` only when every earlier rule passed, and `gate.score` needs `off_stack`. An empty location fails the remote rules (`remote_reason` returns "location").
- **A run.** `run.run` calls, in order: `stop_for_flat_notes`, `stop_for_unfilled_evidence`, `collect_listings`, `changes.flag_edited`, `gate`, `direct.resolve`, `review_and_pay` (`review`, then `pay`), `sort_verdicts` (with `save_verdicts`), `research_new_roles` (`research.research_jobs`, `research.closed_to_home`), `write_note`, `remember_reviewed`, `changes.mark_tracked`, `changes.save` and `report_run`. `report_run` writes the day's run note (`write_run_note`, which replaces `Runs/<date>.md` whole), calibration, Status.md and alerts.
- **Publishing.** `publish.write_note` writes `Ad`, `Company`, `Application` and `Index` once, with `status: "Shortlisted"` and `source` from the listing's `src`. It returns None when the folder's Index exists.
- **Status changes.** `draft.set_status(index, new, only_from)` reads the note again and writes only if the status is still `only_from`. A test in `tests/test_draft.py` fails if anything else calls `set_field` on `status`.
- **The watcher.** `watch.Watcher.look` reads only `roles.index_notes` (`Roles/*/Index.md`). It skips a note changed in the last `SETTLE` (3) seconds. `recover` puts a card left in Drafting back in Generate. On `llm.UnavailableError`, `draft.generate` returns the card to Generate and the watcher pauses drafting for `PAUSE` (30 minutes). With `--runs` it starts the daily run as a separate process (`daily_run`).
- **Old layouts.** `roles.flat_notes` lists `Roles/*.md` whose front matter has `company:` and `role:` (`roles.is_role_note`). `run.stop_for_flat_notes` stops every run while any exists, and `migrate` moves them into folders.
- **Shared state.** `save_state` writes through a temporary file and a rename, but nothing stops two processes interleaving a read and a write. The run reads `seen.json` at its start and writes it at its end (`remember_reviewed`). `changes.save`, `common.add_companies`, `llm.record` (usage, with a thread lock only), `pay.itjobswatch` (`market_pay.json`) and `common._robots_for` each read, change and write a state file. `run.save_verdicts` does the same to the day's verdicts in `REVIEWS` with `write_text`. `publish.write_status` and `write_watcher_status` read Status.md's lines (`status_lines`) and write them back (`save_status`). A watcher's assessment and a run are separate processes, so a write between another's read and write is lost.
- **Calibration.** `calibrate.report` counts as "added by the pipeline" every note whose `source` is not empty.

### Practice elsewhere

- **Server-side request forgery.** OWASP's cheat sheet treats a user-supplied address with "arbitrary destinations" as a case where "Allow lists cannot be used". It asks for a check that rejects "loopback, link-local, private, multicast, and other special-purpose addresses", to "Unmap or canonicalize an address to its native IPv4 form before checking", and to allow only "`HTTP` or `HTTPS`". It warns that "A second, unchecked DNS lookup between validation and connection can bypass these checks". It recommends "an HTTP client mechanism that connects to the validated IP while preserving the original hostname", and to disable redirects or check them ([OWASP SSRF cheat sheet](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)).
- **Python's `ipaddress`.** `is_global` means "globally reachable" by IANA's registries. Python 3.13 "Fixed some false positives and false negatives", including how IPv4-mapped addresses are judged ([ipaddress](https://raw.githubusercontent.com/python/cpython/main/Doc/library/ipaddress.rst)). This project supports 3.12, so the check must unmap addresses itself.
- **Redirects in `urllib`.** `HTTPRedirectHandler.redirect_request` returns a new request, or raises `HTTPError` "if no other handler should try to handle this URL". `urlopen`'s default opener also handles FTP, local files and data URLs ([urllib.request](https://raw.githubusercontent.com/python/cpython/main/Doc/library/urllib.request.rst)).
- **robots.txt.** RFC 9309 covers "automatic clients known as crawlers", says its rules "are not a form of access authorization", and does not address a fetch a person asks for ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt)).
- **File locks.** `fcntl.flock` is "Unix, not WASI"; with `LOCK_NB` a held lock raises `OSError` with `EACCES` or `EAGAIN` ([fcntl](https://raw.githubusercontent.com/python/cpython/main/Doc/library/fcntl.rst)). A `flock` lock is released "when all such file descriptors have been closed" ([flock(2)](https://man7.org/linux/man-pages/man2/flock.2.html)), which a process's exit does. On Windows, `msvcrt.locking` with `LK_NBLCK` raises `OSError` when the bytes are locked ([msvcrt](https://raw.githubusercontent.com/python/cpython/main/Doc/library/msvcrt.rst)). Microsoft: "If a process terminates with a portion of a file locked ... the locks are unlocked by the operating system", though the time this takes varies ([LockFileEx](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex)).
- **Greenhouse.** The job board API has `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{job_id}`. Its sample `absolute_url` is an employer's page, `http://your.co/careers?gh_jid=444444`, so the board's token is not in that address ([Greenhouse job board API](https://docs.greenhouse.io/job-board.html)).
- **The command line.** clig.dev: "The primary output for your command should go to `stdout`"; "Log messages, errors, and so on should all be sent to `stderr`"; "support `-` to read from `stdin`"; "`-n`, `--dry-run`: Dry run"; "Only use prompts or interactive elements if `stdin` is an interactive terminal"; "operations should be idempotent where possible" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)).
- **Model calls.** OWASP's LLM risks ask to keep untrusted content apart (LLM01), to treat model output with zero trust (LLM05), and to "Set timeouts and throttle processing" against unbounded use (LLM10). [The threat model](../threat-model.md) applies them to this tool.

## Decision

We will add an advert by hand through one function, `add.assess`, called by a new command `rolecrawl add` and by the watcher. It fetches one advert, runs the stages for it, and publishes it, as below. It was checked against the fetching, personal data, vault writes, prompts, settings, terminal output and documentation checklists.

### 1. The stub card's life

**Where it lives.** Obsidian creates the stub as `Roles/<title>.md`, beside the role folders. The tool reads stubs with `roles.stubs(cfg)`: every `Roles/*.md` whose `status` is Assess, Assessing, Assess failed or Added. The tool never writes `company` or `role` into a stub. `roles.is_role_note` also returns False for a note with one of those four statuses. So `flat_notes`, `run.stop_for_flat_notes`, `init`'s offer to migrate and `migrate` never take a stub for an old one-file role, even when a user's own view adds `company` and `role` to the card.

**What the watcher reads.** From the front matter: `status`, `advert` (the address) and `generate` (`true` when ticked). The title (the file name without `.md`) is a hint for the company's name, ignored when it is `Untitled` or `Untitled <n>`. The body, everything after the front matter, is pasted advert text when it is not empty.

**When it acts.** A stub may be typed into for a while, and Obsidian renames the file when the title changes. The watcher acts on a stub in Assess only once its path, size and modification time have been the same for 30 seconds of the watcher's own clock (`STUB_SETTLE`), not just the 3 of `SETTLE`. A rename keeps the modification time, so the time is measured from when the watcher first saw that path.

**Transitions.** Every status change goes through `draft.set_status(..., only_from=...)`. It gains an optional `fields` argument, so a status and the properties that go with it are written in one write, which is one sync revision.

| From | To | Who | When | Also written in the same write |
|---|---|---|---|---|
| (none) | Assess | You | The plus on Assess | Obsidian's empty keys |
| Assess | Assessing | Watcher | Settled for 30 seconds, `advert` is filled, and the checks before work pass (below) | `assess_problem` cleared |
| Assess | Assess failed | Watcher | Settled, and `advert` is empty. A link is required even with pasted text: it is the role's link and how duplicates are found | `assess_problem`: "Paste the advert's link into Advert link. Paste its text below if the page cannot be read." (worded so on 2026-12-21: see Amendments) |
| Assess | Assess | Watcher | Settled, but a check before work stops: old-layout notes (`run.stop_for_flat_notes`) or an unfilled evidence file (`run.stop_for_unfilled_evidence`) | Nothing. Assessing pauses for `PAUSE`, with one alert giving the stop's message |
| Assessing | Added | Watcher | The role's folder is written, or the advert is already tracked | `added`: a link to the role's Index |
| Assessing | Assess failed | Watcher | The page, its text and the review all failed, or the review answered with an error | `assess_problem`: what failed, in fixed words that quote nothing |
| Assessing | Assess | Watcher | Claude is out of reach (`llm.UnavailableError`: not signed in, a usage limit, the budget) | Nothing. Assessing pauses for `PAUSE`, as drafting does |
| Assessing | Assess | Watcher | The state lock stayed busy for `LOCK_WAIT` (`StateBusyError`), the first or second time in a row | Nothing. Tried again at the next look, with no pause |
| Assessing | Assess failed | Watcher | The state lock stayed busy the third time in a row (added on 2026-12-21: see Amendments) | `assess_problem`: another rolecrawl process held the shared files for too long, what to check, and to move the card back to Assess |
| Assessing | Assess failed | Watcher | Anything else stops it: a bug, a file that cannot be written | `assess_problem`: "Something unexpected stopped it. The watcher's log has the details." The traceback goes to the log |
| Assessing | Assess | Watcher, on start | `recover` finds a stub left in Assessing | Nothing |
| Assess failed | Assess | You | You drag it back, after fixing the link or pasting text | Nothing; the next `Assess → Assessing` clears `assess_problem` |

A stub you drag anywhere else is left alone. The watcher assesses one stub at a time, in its own one-thread pool, beside the drafting pool. A failure sends one alert, "an advert could not be assessed", through `notify.send`, naming the stub and not the advert's text.

**What becomes of the stub.** The options considered:

| Option | For | Against |
|---|---|---|
| Delete it | Nothing is left behind | The vault checklist says nothing in the vault is deleted, and "deletions sync too" ([Syncing a LiveSync vault](../../vault-sync.md)). A delete while you edit it elsewhere can bring it back as a conflict |
| Move it into the role's folder | Kept with its role | A move is a delete and a create to a sync tool. `roles.document_files` would list it as a document |
| Keep it in place, set to Added | One write, in place, as [decision 0002](0002-how-notes-in-the-vault-are-written.md) has notes written. Your text stays where you typed it | Spent stubs collect in `Roles/` until you delete them |

**Decided by the owner on 2026-12-21: the stub stays in place, set to Added, with `added` linking to the role.** The base's filter does not admit Added, so it leaves the board. The docs say a stub at Added can be deleted at any time.

### 2. Fetching one advert

`collect.advert(url, text="", company="")` returns one listing in the shared shape, plus the board's other listings for pay, and the route it took:

1. **Never-read sites.** A host in the never-read list stops here, asking for the text. LinkedIn, Indeed, Glassdoor and Levels.fyi are never fetched (README, Data sources and terms). The list moves from `llm.BLOCKED` to `common.NEVER_READ`, which `llm.py` and `collect.advert` both read, and gains `levels.fyi`. It stays in the code, not in `data/hosts.toml`: `files.reference` replaces a shipped file whole with your copy, so a copy made to tune pacing would drop the list. It is a project rule, not a preference.
2. **Pasted text.** With `text`, nothing is fetched. The title is the first non-empty line, up to 120 characters. The company is `company`, else the stub's title, else the address's host without `www.`. `src` is `pasted`.
3. **A board the tool reads.** `direct.ats_of(url)` gives `{ats, slug}`. The board's reader runs, and the listing is picked by, in order: the same address after normalising (lower-case host, no trailing slash, no query but `gh_jid`), then a shared `liveness.job_ids` id. The listing keeps the reader's `url`, which is the address a later crawl will produce.
   - **Workday:** the reader only searches, so the detail address is built from the advert's path, as `_workday` builds it from `externalPath`.
   - **SmartRecruiters:** the reader skips titles outside `job_titles`, so the posting's own API address is read directly. Today its robots.txt turns readers away (README), so in practice this ends at step 5.
4. **A page with JobPosting markup.** `common.get(url)`, then `collect.job_postings`. One posting is taken as it is; among several, the one whose `url` matches. `collect.posting_job` builds the listing, `src` is `careers`. A Greenhouse board embedded on an employer's page (`gh_jid` in the address) is tried as Greenhouse first when the page names its board token, as in its embed script's address. Greenhouse does not document that address, so this is a best effort.
5. **Nothing found.** The stub goes to Assess failed, or the command reports the advert as failed, asking for the text.

**`liveness.BOARD` gains** SmartRecruiters (`jobs.smartrecruiters.com/<company>/`), Teamtailor (`<slug>.teamtailor.com`) and Breezy (`<slug>.breezy.hr`), each tested on a saved address. A Teamtailor or Breezy board on the employer's own domain cannot be told from its address. These patterns also change `liveness.tracked_boards`, `liveness.check` and `direct.resolve`, which use the same table: those changes get tests too.

**Duplicates, both ways.** Inside the state lock (section 5), just before writing, `publish.publish` checks the listing against `known_roles` by its `url`, the address as given, and its `key`:

- **Added by hand, then crawled.** The Index stores the reader's `url` as `advert`. The gate then drops the crawled copy because its address is in `known_roles`. The add also puts the `url`, the address as given and the `key` into `seen.json`, as `run.remember_reviewed` does.
- **Crawled, then added by hand.** A role already in `Roles/` or `Archive/` is reported as already tracked, with its folder, and nothing is written. An archived one names `rolecrawl restore`. A role a run reviewed and left out is only in `seen.json`, not `known_roles`, so it is assessed afresh, which is what the user asked for.
- **The same folder name.** If `write_note` returns None because the folder exists, the add reports that folder as already tracked.

**Companies.** Decided by the owner on 2026-12-21, as found here: a company is added to the list only when it is on a supported job board. For step 3, the board goes through `direct.add_boards`, which calls `common.add_companies` and logs it. For steps 2 and 4 nothing is added. A careers-page entry (`{"ats": "careers", "slug": <url>}`) would be read by `collect.careers_page`. On the advert's own page that returns this one posting and stops, never following links, because it found a posting. A listing page is what it needs, and the tool cannot know one. So the role's note says the company's adverts are not on a board rolecrawl reads, and suggests adding its careers page to `watchlist`.

### 3. The address rule

**Rule.** A fetch of another site goes only to http or https, and only to addresses that are public. The check runs on every address a host resolves to, when connecting, so it covers every redirect and DNS rebinding.

**Public** means, after unmapping an IPv4-mapped IPv6 address (`IPv6Address.ipv4_mapped`): `is_global` is true, `is_multicast` is false, and the address is outside NAT64 (`64:ff9b::/96`, `64:ff9b:1::/48`) and 6to4 (`2002::/16`). Those are named because OWASP's list includes NAT64, and Python 3.12 and 3.13 judge some of these ranges differently. Private, loopback, link-local, shared (`100.64.0.0/10`), unspecified and reserved addresses fail `is_global`. If any resolved address fails, the fetch is refused, so a mix of public and private answers cannot be used.

**How, with the standard library.**

- `common.GuardedHTTPConnection` and `GuardedHTTPSConnection` replace the step that opens the socket. They call `socket.getaddrinfo`, check every answer, then connect to a checked address with `socket.create_connection`. HTTPS still verifies the certificate against the host name, because `HTTPSConnection` wraps the socket with `server_hostname` set to it. CPython opens the socket through `_create_connection`, a private name, so a test pins the guard on every Python CI runs.
- `common.OPENER` is an `OpenerDirector` built by hand, not `build_opener`, so it has no `ProxyHandler`, `FTPHandler`, `FileHandler` or `DataHandler`. It has the guarded HTTP and HTTPS handlers, the error handlers, and a redirect handler that refuses any scheme but http and https, with at most five redirects.
- `common.get` (polite) and `common._robots_for` open through `OPENER`. `direct.status` opens through `common.NO_REDIRECT_OPENER`, the same guarded handlers with a redirect handler that follows none, so Join and Jobvite detection keeps working.
- A body over 50 MB (`MAX_BODY`) is cut off and treated as no answer, so one page cannot fill the memory (OWASP LLM10, "inputs do not exceed reasonable size limits"). The limit sits well above a whole board with every advert's text, such as Greenhouse's with `content=true`.
- `polite=False` keeps the system's opener, unguarded. Only `notify_url` and `heartbeat_url` use it, and both are your own addresses, often on your home network.

**For every fetch, not only yours.** Addresses from outside already reach `common.get`: SmartRecruiters' `ref`, links on careers pages, JobPosting `url`s, watchlist pages and redirects from any site. Today any of them can point a fetch at a device on the home network. The rule costs nothing for a public site. A proxy in `http_proxy` or `https_proxy` is no longer used for these fetches, and the docs will say so. Today `urlopen` honours those variables, though no page in the docs mentions it.

**robots.txt for a page you asked for.** The options considered:

| Option | Practice behind it | Effect |
|---|---|---|
| Follow robots.txt, as every other fetch does | The fetching checklist: every request goes through `common.get()`, which follows robots.txt; only your own addresses skip it | A site that turns readers away needs the text pasted |
| Skip it for a fetch you asked for | RFC 9309 covers crawlers and does not address a fetch a person asks for | One page, read like a browser would, from an address you chose |

**Decided by the owner on 2026-12-21: robots.txt is followed for a page you asked for, and a refusal asks for the text to be pasted.** The fetch runs in the watcher, unattended, with the crawler's product token (`common.user_agent`). RFC 9309 says its rules "are not a form of access authorization", and the README promises the sites that robots.txt is followed. Pasting the text costs a few seconds.

### 4. The stages for one advert

`add.assess(cfg, url, text, company, generate, dry_run)` runs outside a run, in this order:

1. `run.stop_for_flat_notes(cfg)`, and unless `dry_run`, `run.stop_for_unfilled_evidence(cfg)`. The watcher runs these before it moves a stub to Assessing, so a stop leaves the stub in Assess (section 1). The address is always the one given: the command requires it, and the watcher requires `advert`.
2. `collect.advert(url, text, company)` (section 2). The listing gets `by_hand: True`.
3. Under the lock, the duplicate check (section 2). Already tracked ends here, reported as success.
4. The gate's rules, with `rules = gate.Rules(cfg)`. `gate.drop_reason` gains `check_location=True`, and `gate.requirements(j, rules)` sets `off_stack` and `years` whatever rule failed; `drop_reason` calls it, so a run's behaviour is unchanged. When the listing has no location (pasted text, or markup without one), `check_location=False` skips the whole block that reads the location field: `in_reach`, "too many office days", "not in reach" and `remote_reason`. "Restricted elsewhere" and US working hours read the text, so they still apply. The note says so: an empty location is missing information, which the gate never treats as a reason to drop. Then `gate.score` and `gate.where_doubt`. The first rule broken is kept as `would_drop`.
5. With `dry_run`, stop here: report what would be added and the rule, with no Claude, no notes and no state written.
6. `review.review([j], cfg)`. `llm.UnavailableError` goes up to the caller (back to Assess, or the command stops). An `error` verdict is a failure (Assess failed).
7. In `add.py`, the verdict is held to the run's thresholds, as `run.sort_verdicts` does: `decision`, then `skills_fit` against `run.FIT_RANK[cfg["tracker_min_fit"]]`. An exclude adds Claude's reason to `would_drop`; a fit below `tracker_min_fit` adds that too. `sort_verdicts` itself is not called, because it saves and logs the batch as a run's.
8. `pay.pay(j, others, cfg)`, with the board's other listings from step 2, or `[j]`. A run calls it only for included roles; here it is always called.
9. `research.research_jobs([j], cfg)`. `research.closed_to_home` is not called: it overwrites the verdict's `reason`, which the note prints as the skills reason. Instead, a `research` whose `open_to_home` is "No" adds "research found it closed to someone living in <country>: <hires_from>" to `would_drop`, and the verdict stays Claude's. A research failure or outage publishes without research, as a run does.
10. `publish.publish(j, cfg, status)` under the lock: the duplicate check again, then `write_note`. The status is `Generate` with `generate`, else Shortlisted. This feature renames nothing. The note is created in that status in its one write, so no `set_status` is needed.
11. Under the lock: `seen.json` gains the `url`, the address as given and the `key`. `changes.remember` stores the fingerprint, except for pasted text, whose words differ from the board's and would read as an edit. `run.save_verdicts([j])` adds the verdict, with `by_hand` and `would_drop`, to the day's file. `direct.add_boards` adds the board.

**Never called:** `write_run_note`, which would replace the day's run note; `report_run`, `write_status` and `publish.notify`, which say a run finished; `calibrate.write`; `collect.collect`, `discover`, `direct.resolve`, `liveness.check`, `changes.mark_tracked`, `source_health` and `prune`.

**Limits.** `max_reviews_per_run` and `max_research_per_run` cap a run, not an add, so they do not apply. Every add is one review and one light research. On the `api` backend, `monthly_budget` still applies, because `llm.create` checks it on every call. On the `claude-code` backend there is no budget: only your plan's usage limits stop calls (`llm.LimitError`).

**What the note says.** `write_note` takes a `status` argument. For a listing with `by_hand`, the Index's `source` is `by hand`, and `Ad`'s `source` keeps where it was read from. `before_you_apply` starts with one point:

- **Added by hand:** "A run would have left this out: <reasons>." Each reason names its rule and its setting. For example: "the pay is under `salary_floor`", "Claude's review excluded it: <reason>", "its skills fit, Low, is under `tracker_min_fit` (Medium)", or "research found it closed to someone living in <country>". With none: "A run would have added it too."
- With no location: "The location rules were not checked: the advert gives no location."
- For steps 2 and 4 of the fetch: "Its company's adverts are not on a job board rolecrawl reads. Add its careers page to `watchlist` to have it checked every run."

### 5. A lock for shared state

`common.locked()` is a context manager. It takes an in-process `threading.RLock`, then an exclusive lock on `STATE/state.lock`, held only while files are read and written, never while waiting for the network or Claude.

- **POSIX:** `fcntl.flock(fd, LOCK_EX | LOCK_NB)`. **Windows:** `msvcrt.locking(fd, LK_NBLCK, 1)` on byte 0. Both are the standard library. The module is chosen by `os.name`.
- **A held lock:** the second process tries again every 0.2 seconds for up to 60 seconds (`LOCK_WAIT`). The sections it guards take milliseconds. Then it raises `StateBusyError`. The command reports that advert as failed and says to try again in a minute. The watcher puts the stub back in Assess. It fails the stub the third time in a row (amended on 2026-12-21).
- **After a crash:** both locks belong to an open file, and the operating system releases them when the process ends. The file stays on disk, empty, and is never deleted. Deleting it would let two processes lock different files.
- **Over NFS:** the docs say to keep the state folder on a local disk. Linux emulates `flock` over NFS with byte-range locks (flock(2)).

`common.update_state(name, change, default)` takes the lock, loads a state file, applies `change` and saves. These move to it: `seen.json` (`run.remember_reviewed`, which merges with the file as it is then), `fingerprints.json` (`changes.save`, merging), `companies.json` (`common.add_companies`), `usage.json` (`llm.record`) and `market_pay.json` (`pay.itjobswatch`). `robots.json` too: `_robots_for` reads the cache, fetches without the lock, then merges its one origin through `update_state`.

Two more writers are not state files, so they take `locked()` directly around their read and write. `run.save_verdicts` holds it from reading the day's file in `REVIEWS` to writing it. `publish.write_status` and `write_watcher_status` hold it from `status_lines` to `save_status`. `publish.publish` takes it around the duplicate check and `write_note`, and a run's publishing goes through `publish.publish` too.

### 6. `source`

A hand-added role's Index has `source: "by hand"`. In `calibrate.report`, `piped` and `medium` leave out `by hand` as they leave out an empty `source`. "What keeps ruling roles out?" leaves out verdicts with `by_hand`, so your own picks do not count as Claude's exclusions. Calibration gains a short section, "Roles you added by hand": how many, and how many a run would have left out, counted by reason from the verdict files' `would_drop`. A rule that keeps coming up there is too strict for you. [Reference](../../reference.md), under role properties, gains `by hand` as a value of `source`. The board does not show `source`.

### 7. The board

- **`STATUSES`** gains three, first: Assess ("you: assess this advert"), Assessing ("pipeline: the advert is being assessed") and Assess failed ("pipeline: the reason is in the card's `assess_problem`"). `BEFORE_APPLYING` grows with them, so the Applied view leaves them out. `DONE` is unchanged.
- **The filter** becomes `file.inFolder(<roles>)` and an `or` of `file.basename == "Index"` and the three Assess statuses. Added is left out, so a spent stub leaves the board.
- **The table views** (Open roles, Applied, Follow up, All roles) each gain the view filter `file.basename == "Index"`. Bases joins a view's filters to the base's with AND, so stubs stay on the Pipeline board only.
- **`formula.role`** becomes `if(note.company, file.asLink(note.company + ", " + note.role), file.asLink(file.basename))`.
- **The Pipeline view** adds `note.advert` and `note.generate` to its `order`, shown as "Advert link" and "Generate when added" (renamed on 2026-12-21: see Amendments). **Cost:** every role's card shows both. Obsidian prints a dash where a value is missing, so a card grows two rows. A separate kanban view for adding would avoid it, but whether the plus there creates a note with that view's keys is untested. **Decided by the owner on 2026-12-21: `advert` and `generate` are shown on every Pipeline card for now.**
- **Property types:** `generate` is `checkbox`. `.obsidian/types.json` is shared by the whole vault, so a `generate` property in your other notes becomes a checkbox too.
- **Colours** in `templates/job-tracker.css`: `.jt-s-assess` and `.jt-s-assessing` yellow, as Generate and Drafting; `.jt-s-assess-failed` red, as Draft failed.
- **Getting it:** existing users get the new base only from `rolecrawl tracker`, or from `init` when it converts notes. `init` on an existing setup will compare the base file with what `tracker.base_yaml` writes, and offer to rewrite it when they differ. `rolecrawl add` prints a hint on stderr while the base lacks Assess. Until then the command works; the board route does not.

### 8. Shortlisted to Shortlist

Withdrawn by the owner on 2026-12-21 (see Amendments): Shortlisted stays.

**Where the word lives:** `STATUSES` (`tracker.py`); `publish.write_note` and the module docstring; `roles.restore` and its docstring; `watch.restore`; `liveness.CHECKED`; `calibrate.report`, twice; `templates/job-tracker.css` (`.jt-s-shortlisted`); the README; `docs/reference.md`, three times; `docs/how-it-works.md`, twice; tests in `test_draft.py`, `test_liveness.py`, `test_research.py`, `test_roles.py` and `test_watch.py`. Outside the code: every role note at that status, in `Roles/` and `Archive/`, and any view you made that filters on it.

**Is it breaking?** [Releases and CI](../releases-and-ci.md#versions) says "A major version means you have to do something". Done automatically, you do nothing. But a view you made that filters on "Shortlisted" stops matching. The status values are documented in [Reference](../../reference.md#statuses), which makes them an interface. Rewriting every note at that status is a bulk change to the vault, and the vault writes checklist treats a change that moves many notes at once as breaking, done by `init` after a backup.

**The options considered:**

| Option | For | Against |
|---|---|---|
| Ship it with this feature, rewriting notes once through `set_status(..., only_from="Shortlisted")` | One release | A burst of sync revisions without a backup. A view you made breaks without notice. Until `rolecrawl tracker` runs, `groupOrder` lacks Shortlist and those cards may disappear from the board |
| Wait for 5.0.0, with `init` rewriting notes after a backup, asking first | Gathered with the held output-stream change, as the owner's rule asks. Other commands stop until it is done | The new column ships with "Shortlisted" beside it |

**Decided by the owner on 2026-12-21: the rename waits for 5.0.0 and goes through `init` as a breaking change.** Until then the column keeps its current name, and nothing in this feature renames it: a new role appears under Shortlisted. This feature publishes at Shortlisted. In 5.0.0, `init` backs up `Roles/` and `Archive/`, asks, rewrites each note through `set_status(..., only_from="Shortlisted")`, and rewrites the tracker. Every other command stops while a note at Shortlisted remains, as they do for an old layout (`restructure.pending_now`). So **the watcher never meets "Shortlisted" after 5.0.0.** Before 5.0.0 it treats it as today. The commit is `feat!` with a `BREAKING CHANGE:` footer saying to run `rolecrawl init`.

### 9. The command line

```
rolecrawl add [--generate] [--text FILE] [--company NAME] [--dry-run] LINK [LINK ...]
```

| Option | What it does |
|---|---|
| `LINK` | One or more advert links. `-` reads them from stdin, one a line; blank lines and lines starting with `#` are skipped |
| `--generate` | Send each role straight to Generate once assessed |
| `--text FILE` | The advert's text from `FILE`, or from stdin with `-`, when the page cannot be read. One `LINK` only, and not with `LINK` `-` |
| `--company NAME` | The company's name, where the text or page does not give it. One `LINK` only |
| `--dry-run` | Fetch and apply the rules only. Nothing is sent to Claude and nothing is written but the robots.txt cache |

**Streams.** On `main`, `ui.say` and `ui.ok` print to stdout, and the held branch moves them to stderr. So `add` uses neither:

- **stdout:** one line per address, tab-separated: the outcome, then the Index note's absolute path, or the address. The outcomes are `added`, `tracked`, `would add` (dry run) and `failed`. Printed with `print`, coloured only through `ui.paint` with `stream=sys.stdout`.
- **stderr:** progress, warnings such as "a run would have left this out", and errors, through `logging` and `ui.error`, as `run` logs today.

**Exit codes.** 0 when every address ends `added`, `tracked` or `would add`. 1 when any failed: every address is tried first, then `sys.exit` says how many failed and why. One exception: when Claude is out of reach, trying the rest is pointless. The addresses not yet tried are printed as `skipped`, and the message says why. 2 for a usage mistake (argparse), 130 for Ctrl+C (`cli.py`). The same address given twice is tracked the second time.

**No terminal.** `add` never asks anything, so it works the same from a script or a timer. `--help` shows examples: one address, `--generate`, `--text -` with a pipe, and `-` reading a file of addresses.

**On a server.** With no shell, the board is the way in. With one, `docker compose exec rolecrawl rolecrawl add <url>` runs it in the running container.

### 10. Settings

None. `STUB_SETTLE`, `LOCK_WAIT`, `MAX_BODY` and `NEVER_READ` are the same for everyone, so they are constants in the code.

### 11. Out of scope

- The mobile app, which was not tested.
- Reading LinkedIn, Indeed, Glassdoor or Levels.fyi: their adverts need pasted text.
- SmartRecruiters and Pinpoint while their robots.txt turns readers away: pasted text.
- Adding a careers page to `watchlist` for you, and guessing a careers page from an advert.
- Assessing again a role already tracked, and importing many adverts from a file other than through `-`.
- A title from Claude for pasted text: it is the first line.
- Proxies.
- The address rule inside Claude's own web search and fetch, which runs in Claude Code or Anthropic's servers, not in rolecrawl.
- The rename itself, which ships in 5.0.0.

### 12. Pull requests

Each merges on its own, in this order. Tiers are what `scripts/check_change.py` gives.

**A. `fix(common): fetch only public addresses, over http or https`.** `common.py`, `direct.py`, `tests/test_web.py`, the fetching checklist, the threat model, docs. Ask, because it changes a checklist (`ASK_PATHS`). No golden run.

- [ ] A fetch to a loopback, private, link-local, shared, multicast, unspecified, reserved, NAT64 or 6to4 address is refused, for IPv4, IPv6 and IPv4-mapped IPv6. Tested with a faked resolver.
- [ ] A redirect to such an address, or to a scheme other than http or https, is refused; a sixth redirect is refused.
- [ ] A host that resolves to one public and one private address is refused.
- [ ] The socket connects to the address that was checked: a resolver that answers differently the second time cannot change it. A test pins the guard on Python 3.12 to 3.15.
- [ ] HTTPS still checks the certificate against the host name.
- [ ] `get` and `_robots_for` use `OPENER`; `direct.status` uses `NO_REDIRECT_OPENER` and still sees a redirect as one; `get(polite=False)` uses neither.
- [ ] A body over `MAX_BODY` returns None; a large saved board under it reads as before.
- [ ] Reference, the fetching checklist and the README's Data sources and terms say so, and that proxies are not used.

**B. `fix(common): one lock for the files a run and the watcher both save`.** `common.py`, `run.py`, `changes.py`, `llm.py`, `pay.py`, `publish.py`, tests, docs. Ask, as it touches `llm.py`. Needs a golden run.

- [ ] `common.locked()` works on POSIX and Windows, chosen by `os.name`. The Windows branch is tested with a faked `msvcrt`.
- [ ] A second process waits, then raises `StateBusyError` after `LOCK_WAIT`. Tested with two real processes.
- [ ] A process killed while holding the lock leaves nothing that stops the next. Tested.
- [ ] Each state file named in section 5 is written through `update_state`. A test fails if `save_state` is called on one of them directly.
- [ ] `save_verdicts`, `write_status` and `write_watcher_status` hold `locked()` from their read to their write. Tested by faking a second writer between the two.
- [ ] `_robots_for` holds no lock while it fetches.
- [ ] Reference lists `state.lock` under the state folder, and says to keep that folder on a local disk.
- [ ] `remember_reviewed` and `changes.save` merge with the file as it is when written: an entry another process added meanwhile survives.
- [ ] `publish.publish` checks `known_roles` and writes inside the lock; `run` publishes through it.

**C. `refactor(gate): check requirements and location apart from the other rules`.** `gate.py`, `tests/test_gate.py`. Show. The golden cases' `expect_gate` all still pass.

- [ ] `drop_reason(j, r)` gives the same answer as before for every golden case and every existing test.
- [ ] `requirements(j, r)` sets `off_stack` and `years` whatever rule fails.
- [ ] With `check_location=False`, `in_reach`, office days, "not in reach" and `remote_reason` are skipped; "restricted elsewhere" and the rest apply in order.

**D. `feat(collect): read one advert from its address`.** `collect.py`, `common.py`, `liveness.py`, `direct.py`, `llm.py`, tests. Ask. Needs a golden run, for `llm.py`.

- [ ] Each route of section 2 is tested on saved responses: each reader, Workday's detail address, JobPosting with one and several postings, a Greenhouse page with `gh_jid`, pasted text, and a never-read host.
- [ ] The listing keeps the reader's `url`.
- [ ] `BOARD` recognises SmartRecruiters, Teamtailor and Breezy addresses. `tracked_boards`, `check` and `resolve` are tested with them.
- [ ] `common.NEVER_READ` holds the four sites and their country domains; `llm.BLOCKED` is built from it.
- [ ] The README's Data sources and terms and Reference say what a hand-added advert fetches.

**E. `feat(add): add an advert by hand from the command line`.** `add.py`, `cli.py`, `publish.py`, `run.py`, `calibrate.py`, `draft.py`, tests, docs. Ask. No golden run: `review.py`, `llm.py`, the review prompt and the golden files are unchanged, and `draft.py` is outside `GOLDEN_PATHS`. As the prompts checklist asks for a prompt outside the review, the drafting fix is checked by its tests and a draft the owner reads.

It carries the fix the owner agreed to for `draft.brief`, which builds its `<advert>` block by hand. This is the first pull request where pasted text reaches an `Ad` note and so a draft, so the fix lands no later than the exposure.

- [ ] `rolecrawl add` runs section 4's steps in order, and none of the functions it lists as never called. A test mocks each stage and checks the calls.
- [ ] An advert that breaks a rule, is excluded, fits below `tracker_min_fit` or is closed to you is published, and its Index says which, naming the setting.
- [ ] Already tracked (`Roles/` or `Archive/`, by `url`, given address or `key`) writes nothing and exits 0.
- [ ] `--generate` creates the Index at Generate. `--dry-run` calls no Claude and writes no note or state.
- [ ] Results go to stdout only, one tab-separated line each; messages go to stderr only. Tested by capturing both.
- [ ] Exit codes 0, 1 and 2 as section 9 says. `-`, `--text -` and their misuse are tested.
- [ ] `source` is `by hand`. Calibration leaves those roles out of `piped` and `medium`, and their verdicts out of "What keeps ruling roles out?". It counts them in their own section.
- [ ] A role research finds closed to you keeps Claude's own reason in its Fit section; the finding is in "Added by hand".
- [ ] When Claude is out of reach, the addresses not yet tried print `skipped`, and the command exits 1.
- [ ] `draft.brief` builds its advert block with `files.as_data` and follows it with the line saying it is data. A test shows an advert holding `</advert>` cannot close its block.
- [ ] Reference has the command and options, `by hand`, and the new messages. Operations has the how-to "Add an advert from the command line". How it works and the README's daily use say what happens.

**F. `feat(watch): add an advert from the board`.** `tracker.py`, `templates/job-tracker.css`, `watch.py`, `draft.py`, `roles.py`, `init.py`, tests, docs. Ask (`STATUSES`, `init.py`). No golden run. The board and the watcher ship together, so the column never exists without the watcher acting on it.

- [ ] `STATUSES`, the filter, `formula.role`, the Pipeline `order`, the property types and the CSS are as section 7 says. A test compares `base_yaml` with them.
- [ ] Every transition in section 1's table is tested, each through `set_status` with `only_from`; a card you move meanwhile stays put. That includes a check before work stopping, a busy lock, and an unexpected error.
- [ ] The table views show Index notes only.
- [ ] A stub is acted on only after `STUB_SETTLE`, measured from first sight, and a rename restarts it.
- [ ] `flat_notes`, `stop_for_flat_notes` and `migrate` ignore stubs, even with `company` and `role` keys.
- [ ] `recover` returns a stub in Assessing to Assess. Claude out of reach returns it to Assess and pauses assessing.
- [ ] Assess failed writes `assess_problem` in fixed words that quote nothing, and sends one alert.
- [ ] `init` offers to rewrite tracker views that differ from `base_yaml`.
- [ ] Reference has the statuses, the stub's properties, the watcher's rows and the alert. Operations has the how-to "Add an advert from the board". How it works has the stub's life.

**G. `feat!: rename Shortlisted to Shortlist`.** Withdrawn on 2026-12-21: it will not be made (see Amendments). Held for 5.0.0 with the output-stream branch. Ask, breaking.

- [ ] `init` backs up `Roles/` and `Archive/`, asks, rewrites each note at Shortlisted through `set_status`, and rewrites the tracker.
- [ ] Every other command stops while a note at Shortlisted remains.
- [ ] Every place listed in section 8 says Shortlist; the CSS class is `.jt-s-shortlist`.

## Amendments

- **2026-12-21, a lock that stays busy.** The owner changed the row for a busy lock in section 1. A card that meets a busy lock three times in a row now goes to Assess failed, with one alert. Before, it was tried at every look. Each try can repeat Claude's review and research before it meets the lock, so a lock held for good would spend without end. A success, another failure or an outage resets the count. The count is kept in the watcher's memory, so a restart starts it again at zero. A stop inside the work counts too, as it can come after the review: the third in a row fails the card with the message for anything unexpected.
- **2026-12-21, one name for each action.** The owner asked that the board and the command line call each action and thing by one name. So the card's labels are now "Advert link" (was "Advert address") and "Generate when added" (was "Draft when assessed"), matching `--generate` and the Generate column. The command's metavar is `LINK` (was `URL`), and its help, messages and the docs say "link" for an advert's address. "Advert link" is the term released versions already used. The message for a card with no link is now "Paste the advert's link into Advert link. Paste its text below if the page cannot be read." Statuses, property keys and option names are unchanged.
- **2026-12-21, the names of decision 0009, one vocabulary.** The owner accepted a vocabulary drawn from other tools. So what was built uses these names, where this note says the earlier ones:

  | This note says | Built as |
  |---|---|
  | Assess, Assessing, Assess failed | To add, Adding, Add failed. Added is unchanged |
  | `assess_problem` | `why_failed` |
  | `--generate`, the property `generate`, "Generate when added" | `--draft`, `draft_when_added`, "Draft when added". The role is still added at the status Generate |
  | The result word `tracked` | `already tracked` |
  | "an advert could not be assessed", "assessing is waiting", "drafting is waiting" when both wait | "an advert could not be added", "adding is waiting", "drafting and adding are waiting" |
  | A stub card | A card you add. The code still calls it a stub |
  | `add.assess` | `add.add_advert` |

  The CSS classes are `.jt-s-to-add`, `.jt-s-adding` and `.jt-s-add-failed`.
- **2026-12-21, Shortlisted stays.** The owner withdrew the rename of Shortlisted to Shortlist (section 8), following decision 0009. Pull request G will not be made, and Shortlisted stays everywhere.

## Consequences

- You can add any advert you find, from the board or the command line, and it arrives as an ordinary role with its pay, fit and research. Where the tool disagrees, the note says why, instead of the tool deciding for you.
- Every fetch the tool makes is kept off your home network. A watchlist page or a careers site that resolves to a private address stops working, and a proxy in the environment is no longer used.
- A run and an add can no longer lose each other's writes. A command can stop with "busy, try again in a minute" when another process holds the lock for a minute, which should not happen in practice.
- A note in your vault can now start a fetch and spend Claude credit. Anything that can write your vault, on any device or sync server, can do so. The address rule, robots.txt and the one-at-a-time watcher bound what that costs, with `monthly_budget` on the API and your plan's limits on Claude Code. [The threat model](../threat-model.md) records it.
- Every card on the board grows two rows, "Advert link" and "Generate when added". A separate view for adding may replace them later, once tested.
- Spent stubs stay in `Roles/` at Added until you delete them.
- Adverts on SmartRecruiters, Pinpoint, LinkedIn, Indeed, Glassdoor and Levels.fyi need their text pasted.
- A company found only through a careers page is not read by later runs unless you add it to `watchlist`.
- Nothing here is breaking. To see the Assess column, existing users run `rolecrawl tracker`, or accept `init`'s offer. The rename waits for 5.0.0.
- The threat model's gap in `draft.brief` is fixed in pull request E. Pull request A covers the missing size limit on a page. The other gaps it found are a follow-up round after this feature: deep research holding your evidence with web access, raw Markdown from adverts in notes, unchecked registry slugs, Levels.fyi missing from `llm.BLOCKED` (pull request D adds it, so it closes there), the claim check trusting numbers from the `Ad` note, and no budget on the Claude Code backend.
- The docs gain: Reference entries for the command, its options, the three statuses, Added, the stub's properties (`advert`, `generate`, `assess_problem`, `added`), `by hand`, `state.lock`, the alert and each new message. Operations gains two how-tos, one per route. How it works gains the stub's life and the address rule. The README's daily use and Data sources and terms change. The threat model gains this feature's rows.
