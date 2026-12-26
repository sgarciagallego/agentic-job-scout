<!-- Diátaxis: reference -->
# Threat model

What rolecrawl trusts, what it protects, and how the code meets each threat. It follows the OWASP Top 10 for LLM applications, 2025 edition, for the risks that apply. Each heading names its risk, such as [LLM01](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md). It adds server-side request forgery, after [OWASP's cheat sheet](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md).

It describes the current code. Each mitigation names the function or file that does it. A gap is something the code does not prevent, and every open one is under [Known gaps](#known-gaps). A limit that comes with a mitigation is stated beside it. A change that adds an input or an asset adds its row here. The sources are listed in [Sources](sources.md).

<a id="trust"></a>

## 🤝 Trust

| Input | Trusted? | Why |
|---|---|---|
| Advert text, from a job board, a feed or a careers page | No | A stranger writes it, and it reaches the AI, your notes and your drafts |
| Any page or feed a fetch returns | No | The site, or anything between, chooses what comes back |
| A redirect, a link on a page, a JobPosting `url`, SmartRecruiters' `ref` | No | Each is an address a site chose |
| The career-ops registry of employers' job boards, which `discover` reads | No | Anyone can propose a row, and its slugs become addresses |
| The AI's answers | No | An advert can steer them |
| Notes in the vault that start work | Partly | You write them, but so can any device or sync server with access to the vault |
| The CV file you give `init` | Partly | You chose it, but it can be damaged, renamed, or made by a program nobody knows |
| Obsidian's own list of vaults, `obsidian.json` | Partly | Another program writes it. `init` reads the folders named in it, to offer them, and never writes it (`questions.vaults`) |
| `config.toml`, your evidence, your master CV | Yes | Only you edit them, in your own folders |
| The shipped code, prompts and data | Yes | Each change passes review and CI before it merges |

<a id="assets"></a>

## 💎 Assets

| Asset | Where | Harm if lost or leaked |
|---|---|---|
| Your evidence and master CV | `evidence_file`, `master_cv` | Your work history, contact details and address |
| Drafted CVs and cover letters | The role's folder, or `documents_dir`, with earlier ones in `.bin` and `Earlier documents` | The same, tailored to an employer |
| The PDFs of `preview` | `~/.cache/rolecrawl/preview/` | Your whole master CV, with no value from `secrets_file` (`preview.chosen`) |
| Your settings | `config.toml` | Salary floor, places, values and the rules you set |
| An AI's key or token | `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY` and the other names in `ai.all_keys()`, the `env` file | Spend on your account |
| The vault | `vault` | Your notes, including names an advert gave |
| Your home network | Where rolecrawl runs | Routers, servers and devices that trust anything inside |
| The tool's own state | `~/.local/state/rolecrawl/`, `~/.local/share/rolecrawl/` | Adverts reviewed twice, job boards forgotten, spend miscounted, a card moved back that takes nothing away |
| The CSV export | Wherever `--output` or `tracker_csv_file` puts it | Every tracked role, your progress and what you typed in `motivation` and `dealbreaker`, or in an older note's `contact` and `referral`. `contact` is another person's name. The file holds no evidence, CV, draft, note text or setting |

<a id="threats-and-mitigations"></a>

## 🔒 Threats and mitigations

### Prompt injection (LLM01)

An advert can carry instructions for the AI, hidden or plain.

| Mitigation | Where |
|---|---|
| Text hidden from readers is removed: invisible styles, scripts and zero-width characters | `listings.clean` (`INVISIBLE`, `INVISIBLE_CHARS`) |
| The advert goes in a block it cannot close, followed by a line saying it is data | `files.as_data` and `files.DATA`, in `review.advert_block`, `research.light`, `research.deep` and `draft.brief` |
| The AI answers in a schema, and the code reads only its fields | `review.SCHEMA`, `research.LIGHT_SCHEMA`, the schemas in `draft.py` |
| The review holds the AI to its own answer on location | `review.settle_location` |
| An older role's notes, which hold what the AI read on the web, go in a block they cannot close when they are written again. The call has no tools. Code refuses an answer with a link, a number or a date that the notes lack. So it does one that loses a gap, a doubt or a "not" | `reformat.ask`, `reformat.faults`, `faithful.py` |
| The drafting prompts say everything given is data | `prompts/draft-cv.md`, `prompts/draft-letter.md` |
| A draft's advert, prepared sections, company profile and other openings each go in a block they cannot close. So do the coverage reading's wants, letter, CV, evidence and notes. None can open another, such as `<my_notes>`, or a part of the letter's instructions, such as `<rules>`, nor can a failed check a retry quotes | `draft.outside` and `draft.unblocked` (`BLOCKS`), in `draft.brief`, `draft.draft` and `draft.read_coverage` |
| Text above `Index`'s "My notes" heading cannot pass for your notes, which the letter prompt follows | `draft.my_notes`, read from the last line with that heading; `roles.inert` escapes a `##` line from the AI |
| Your `motivation` cannot close or open a block of a prompt, and the board never reads it, or an advert's pay, as HTML | `draft.motivation` puts it on one line through `draft.unblocked`; `tracker.FORMULAS` shows it as plain text, and pay through `escapeHTML` |

Open: a page the AI read can shape a draft ([Known gaps](#known-gaps)).

### Sensitive information disclosure (LLM02)

| Mitigation | Where |
|---|---|
| Research that can read the web is never sent your evidence, your about-you text or your name. Of you, deep research's web step is sent only the language `locale` names. Light research is also sent your `country` and `personal_values` | `research.find_out`, `research.light`, `research.NOBODY` |
| Deep research reads your evidence in a second step, which has no tools | `research.write_up`, `llm.writing` |
| On the API, the fetch tool "can only fetch URLs that have previously appeared in the conversation context" ([Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool.md)). Claude Code's documentation states no such rule for its own. This narrows [the first known gap](#known-gaps) and does not close it | Anthropic's servers |
| An AI's key goes to one address. A redirect is never followed, the certificate has to be right, and the key is in a header alone | `ai_http.exchange`, `ai_http.connected`; a test sends each kind of redirect to a second server and looks for the key there |
| What an AI says went wrong can quote the key or the question back. The key, every e-mail address and any 12 characters in a row that are in the question too are taken out before it is kept | `ai_http.clean`, which `ai_http.send` puts every failure through, and `ai_http.refusal` |
| Nothing is left to be stored beyond what an AI's terms say | `store` in `ai_responses.request` and `ai_gemini.request` |
| OpenRouter passes a question on to another company. It is asked for only those that do not train on it | `KINDS` in `ai_responses.py` (`data_collection`) |
| A model on your own computer is never one that its program passes on to its maker's servers | `KINDS` in `ai_responses.py` (`away`), checked in `ai_responses.ask` before anything is sent |
| Logs and alerts never quote your letter, CV, evidence or settings. A log can hold a file's path, which can hold your name. An alert can hold the name of a role, a card or a setting | `names.short`, `names.Plain`, `read_back.Fault`, `run.log_without_reasons`, `watch.failed`, the summary of a `ConfigError` |
| A key typed in `init` never shows on the screen. It goes into the key file alone, which is made readable only by you first. No message, log, state file or setting has it | `ui.ask_hidden`, `choose_ai.keep_key`, `files.save_key`; tests look for a fake key in what is printed and saved |
| The key file is read as data, never by a shell. Only the names in `files.ENV_NAMES` are taken, and its warnings name the file and line numbers, never a value. A key file or `secrets_file` other users can read gives a warning on Linux and macOS | `files.load_env`, `files.shared_warning`, `render.secrets`; tests plant a fake key and look for it in every warning |
| What `doctor --report` prints is made to be posted in public. Each line is one of rolecrawl's own sentences, and anything of yours stands apart from it, for your screen alone. A setting is named and its value left out | `doctor.Check` (`text`), `doctor.show`, `doctor.in_which`; a test fills a home with made-up details and looks for each |
| Of what `claude auth status` says, only whether you are signed in is read. Your address and organisation, which it says too, are passed over | `ai_claude_code.signed_in` |
| Without text from `pdftotext`, the checks read the draft's HTML. Each placeholder with a value in `secrets_file` is filled with its own name, never its value, so no text, message or file holds one | `check_docs.check`, `page_text.html_text` |
| Your folders are created readable only by you | `files.make_dir` (0700) |
| An earlier draft is deleted after `keep_binned_days`, so copies of your CV do not pile up. The log line names the role and the date, never what was in it | `binned.empty` ([decision 0041](decisions/0041-a-bin-that-empties-after-30-days.md)) |
| `Evidence.md` started from your CV leaves out what looks like your email address, phone number and street, as it goes with every advert. They are found by their shape, so one can be missed: `init` says to read the file | `cv.without_contact`, `init.start_evidence` ([decision 0050](decisions/0050-setup-in-six-questions.md)) |
| A PDF's properties name you and not the browser or the system that printed it | `pdf_properties.finish`, in `render.to_pdf` |
| Tests never read your folders | `tests/__init__.py`, `CFG` in `tests/support.py` |
| The documents server listens on this machine only, unless you open it | `DOCUMENTS_BIND` in `deploy/compose.yaml` |
| The CSV export is written only when asked, by `export` or by `tracker_csv_file`, never into rolecrawl's own folder. On Linux and macOS it is readable only by you | `export.export`, `tempfile.mkstemp`, `files.own_folder`, `settings.problems` |
| Each `claude -p` carries only what rolecrawl sends. It starts in a new, empty, private folder. Your CLAUDE.md files, auto memory, Claude Code settings, hooks, skills, plugins and MCP servers are off | `ai_program.run`, `ai_claude_code.claude_env`, `ai_claude_code.CC_COMMON`, `ai_claude_code.CC_SETTINGS` ([decision 0011](decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md)) |
| That folder is never the project folder, the vault or your home folder itself. `claude -p` runs the hooks in a project's `.claude/settings.json`, and "Project `settings.json` loads from `<cwd>/.claude/` with no parent-directory fallback" ([Agent SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features.md)) | `ai_program.run`; the tests of its folder in `tests/test_llm.py` |
| Only managed instruction files may load, under both names of the built-in plugin that reads them | `instructionFiles` in `ai_claude_code.CC_SETTINGS` |
| A file an advert names with `@` is not read. Taking the tools away would not stop it: such files "are added without any tool call" ([hooks](https://code.claude.com/docs/en/hooks.md)) | `CLAUDE_CODE_DISABLE_ATTACHMENTS` in `ai_claude_code.claude_env` |
| Claude Code is never given `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`, whatever set them. It would bill either ahead of your plan. While either is set, it is not given `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS` either. A gateway address without its token would carry your claude.ai sign-in to that gateway | `ai_claude_code.API_CREDENTIALS`, `ai_claude_code.GATEWAY`, `ai_claude_code.claude_env` ([decision 0016](decisions/0016-claude-code-is-never-given-an-api-key.md)) |
| `claude` is started by the full path `files.program_path` finds, never one from the current folder, and never through `cmd.exe`. On Windows an npm install's `claude.cmd` or `claude.bat` stops the call. Windows would read its arguments by shell rules | `ai_program.find` |
| Codex starts in a new, empty folder too, with a settings folder that is rolecrawl's alone. Your own Codex settings, AGENTS.md files, skills, plugins, hooks and MCP servers are off | `scratch.folder`, `ai_program.home`, `ai_codex.BAN` |
| Codex's environment is made from nothing. A name has to be on a list to be passed on, so no key or token of any other program reaches it | `ai_program.bare_env`, `ai_program.NEEDED` |
| Your sign-in to Codex is linked and never copied, and rolecrawl never reads it. Codex renews it with a token that works once, so the first call after a quiet minute goes alone | `ai_codex.share_sign_in`, `ai_program.first_alone` |
| What Codex saves of a question is deleted after each call, also one that failed or ran out of time | `scratch.folder`, `ai_codex.KEPT`, `ai_program.sweep` |

Open: what research that can read the web was sent, your account's email address, and the key in every command ([Known gaps](#known-gaps)).

What these mitigations leave in place:

- **The rest of the environment.** `ai_claude_code.claude_env` passes each `claude -p` everything but the names above and `CLAUDE_CODE_PLUGIN_DIRS`. Claude has no shell or file tools there, so it cannot read them.
- **Another way to pay.** Claude Code uses a cloud provider first, then `ANTHROPIC_AUTH_TOKEN`, then `ANTHROPIC_API_KEY`. A provider set up in the environment is passed on: `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` or `CLAUDE_CODE_USE_FOUNDRY`, with their credentials.
- **Your organisation's settings.** Managed settings, a managed CLAUDE.md and server-managed settings still apply, an `apiKeyHelper` there included.
- **Your own Claude Code settings are never read** (`--setting-sources project`). So a credential kept there does not work for rolecrawl.
- **What Claude Code adds itself:** its system prompt, its tool descriptions, the working folder's path, and the platform and OS version.
- **A folder below your home folder.** On Windows, each call's temporary folder is inside your profile. The same is true wherever `TMPDIR` is inside your home folder. The environment variables and the `managed-only` setting still keep your CLAUDE.md, AGENTS.md and rule files out. Python 3.12.4 and later make the folder readable by you alone. A folder outside the profile, such as under `C:\ProgramData`, would be readable by other users, and they could plant instruction files above it.
- **Mods.** Claude Code's documentation does not say whether `disableAllHooks` stops the code of a mod, which a plugin can carry. Plugins themselves are off.

The switches keep your own instructions out of a call. That is checked by hand on Claude Code 2.1.353, the version the `Dockerfile` pins. No test calls an AI, so check again when that version moves.

### Supply chain (LLM03)

| Mitigation | Where |
|---|---|
| Standard library only, with `anthropic` optional | `pyproject.toml` |
| Every Python package CI and the image install is pinned and hashed | `requirements/`, [decision 0004](decisions/0004-pinned-and-hashed-supply-chain.md) |
| A change to the checks is judged by the base branch's copy of them | `scripts/check_change.py`, [Workflow](workflow.md) |
| Feeds are parsed by an expat that refuses entity bombs | The comment on the `ElementTree` import in `sources.py` |
| A job board's slug is used only if its applicant tracking system (ATS) could have it, so its address stays on that ATS's host. A registry row, a found job board and a watchlist page are each checked | `job_boards.slug_ok` (`SLUGS`), in `discover.registry`, `job_boards.add_companies`, `ats.board`, `one_advert._from_board`, `discover.light` and `run.watchlist_boards` |
| `discover` clones one fixed repository, without submodules, and checks out some of its files. It commits nothing, merges nothing and applies no patch. It runs no `git fast-import`, no `git fast-export` and no Perl. The scan before a release passes a vulnerability that Debian has not fixed. Debian lists those for [git](https://security-tracker.debian.org/tracker/source-package/git) and [perl](https://security-tracker.debian.org/tracker/source-package/perl) | `discover.registry` (`REPO`) |
| The image's own packages, git and Perl among them, follow Debian's security updates. A weekly audit reports a critical or high vulnerability that has a fix, and the image is rebuilt | `Dockerfile`, `.github/workflows/audit.yml`, [What a release publishes](releases-and-ci.md#what-a-release-publishes) |

### Improper output handling (LLM05)

| Mitigation | Where |
|---|---|
| What the AI wrote in a draft is read by a parser and written again. An element, an attribute or an address is kept only when a list allows it, or when it stands in your master CV. Nothing that loads, runs, submits or moves the page is on the lists, in CSS and SVG too | `safe_html.cleaned`, in `draft.cv_html` and `render.safe_page` |
| Your master CV's head is trusted, and still loses scripts, frames, `<base>` and any `<meta>` that acts on the page | `master_cv.parts`, `render.clean_head` |
| A private value is filled in as text only. In an attribute it is left as its placeholder, and the draft fails its check. The one exception is an attribute your master CV has, word for word | `render.safe_page`, `safe_html.in_attributes`, `render.misplaced`, `check_docs.check` |
| A private value is filled in only when a file that only you write asks for it by name. Those are your master CV, your writing guides, your own words in `config.toml`, and a line you added to a drafting prompt. Your evidence and a role's notes never count. Any other known name in a draft fails its check | `render.asked_for`, `render.fillable`, `render.unasked`, `check_docs.placeholder_fails` |
| Text that prints nowhere cannot reach the PDF as its title or an image's alternative text. An icon's label is kept only when it is your own, with no placeholder. Attributes that point at another element's text are never kept | `safe_html.LABELS`, `safe_html.FROM_ELSEWHERE` |
| Only the images and fonts that your master CV or your settings name are put in the page, and the fonts that ship with rolecrawl. A saved draft keeps those it was made with. Yours come from your master CV's own folder, and a path that leads out of it is refused | `render.embed`, `render.beside`, `theme.image`, `theme.Look.fonts` |
| A photo's metadata, such as the place where a phone took it, is left out of the page that is printed. A browser puts a JPEG in the PDF as the file is, so an employer could read it there | `pictures.without_metadata`, in `render.to_pdf` |
| The browser that prints has no way to the network. Every name and address fails to resolve, and its only proxy cannot exist. The options were tried on Linux, with Chromium and Chrome for Testing, and not with Chrome and Edge on macOS and Windows. A browser policy your organisation sets can name a proxy of its own, which wins. The cleaning and the page's policy do not depend on the options | `render.OFFLINE` |
| The page with your private values is in a locked temporary folder. When a print is killed, the next command removes the folder. It never removes one in use, or follows a link. Until that command or the watcher starts, the folder stays | `scratch.folder`, `scratch.sweep` |
| A company or a title in an alert reaches a desktop notification as an argument only, never inside a script or a shell command. On macOS the AppleScript is fixed and reads the title and message from its arguments | `notify.desktop` (`APPLESCRIPT`) |
| The page being printed carries a policy that lets it run and load nothing. The saved HTML does not | `render.safe_page` (`CSP`) |
| The browser is started by its full path, with a list of arguments and no shell. The options are the same on Linux, macOS and Windows | `render.browser`, `render.to_pdf` |
| In a container, or when run as root, the browser starts with more options, `--no-sandbox` among them. Its own sandbox needs what a container lacks. In a container, the boundary is the container: its user, and the folders you mount in it. `deploy/compose.yaml` takes away its capabilities and limits its processes ([What the container may do](container.md#what-the-container-may-do)). As root outside a container, nothing replaces the sandbox | `render.to_pdf`, `Dockerfile`, `deploy/compose.yaml` |
| A PDF's pages are counted by a parser that reads at most 32 MiB and follows at most 32 tables. On a damaged or hostile file it gives no count, never a wrong one, a hang or a traceback | `pdf_pages.page_count` (`MAX_PDF`, `MAX_TABLES`) |
| The documents server sends its own policy with each draft's HTML. It allows no script and no form, and loads nothing from another site | `deploy/documents.conf` |
| The board's rating pills show only values the schema allows | `pill` in `tracker.py`; `skills` and `values` come from enums in `review.SCHEMA` |
| A company, a title, a place and the pay are cut at a length that no rule is slow on | `listings.job` (`MAX_NAME`, `MAX_FACT`) |
| Control characters are removed from an advert before anything reads it, so none reaches a note's properties, a log or the terminal | `listings.printable`, in `listings.job` |
| `why` shows adverts from saved files, notes and the AI's reasons. It takes the control characters out of every line again, as an older version or another program may have written the file | `why.say`, `why.point` |
| A role's name or an advert's link, in a command that rolecrawl gives you to type, can run nothing in a shell | `files.argument`, `why.typed` |
| Text from a job board is escaped in the run note | `publish.md_text`, `publish.md_url` |
| The address in `website` comes from an advert or the AI, and you may open it. Code builds it again from its parts. It refuses one with a user name, a port, an IP address or a name on your own network. It also refuses a job board's and a directory's. rolecrawl never opens it | `website.from_links`, `website.from_answer` |
| Every answer is held to the schema it was asked for. One that does not fit is asked for once more, then given up | `llm.usable`, `llm.fitted`, in `llm._ask` |
| The AI's own words about a failure can quote what it was sent. So they never reach a note, an alert, a log or the terminal. Each fault has fixed words. What the AI said goes to a file in the logs folder, and to the day's reviews file | `llm.WORDS`, `llm.explained`, `llm.keep`, `publish.REVIEW_FAILURES` |
| Advert text and the AI's answers in a CSV cannot start a formula. A cell starting with `=`, `+`, `-`, `@`, a tab, a line break or their full-width forms gets a `'` first. That is [OWASP's list](https://raw.githubusercontent.com/OWASP/www-community/master/pages/attacks/CSV_Injection.md) in full | `export.safe_cell` (`FORMULA_STARTS`) |
| Advert text and the AI's answers reach a role's notes with images, embeds, HTML, non-web links, code block languages, Dataview queries and Templater commands escaped | `roles.inert` and `roles.inline`, in `roles.ad_note`, `roles.company_note`, `roles.light_sections`, `roles.log_line`, `publish.index_body`, `publish.write_note`, `publish.write_run_note`, `research.deep` and `draft.record`. Templater's `<%` is broken up in properties too, in `index_note.frontmatter_block` and `publish.md_text` |
| An advert cannot vouch for a claim about you, as a stranger wrote it. A number found only in the advert fails on a CV, and in a sentence of the letter about you. Elsewhere it is a warning, and so is a short decimal such as "1,5" in a language that writes a comma there. A tool named only in the advert fails | `verify_claims.number_problems`, `verify_claims.py` ([What the checks test](drafting.md#how-each-check-decides)) |

### Excessive agency (LLM06)

| Mitigation | Where |
|---|---|
| Each call gets only the tools its task needs. OWASP: "Limit the extensions that LLM agents are allowed to call to only the minimum necessary" ([LLM06](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM06_ExcessiveAgency.md)) | `llm.verdict`, `llm.writing`, `llm.research` |
| The review, drafting and the step of deep research that reads your evidence have no tools | `llm.verdict` and `llm.writing` (`--tools ""`, or no tools on the API) |
| Research has web search and fetch only, with no files, commands or MCP servers. The never-read sites are blocked | `llm.research`, `ai_claude_code.CC_WEB`, `ai_anthropic.web_tools`, `ai_responses.request`, `--strict-mcp-config` |
| The word of OpenAI or OpenRouter is not taken for what it read. Every address it reports or writes is checked, and research that names a never-read site, or that came without a search, is thrown away | `ai_responses.check_research` |
| Codex is made to run commands and change files, so each tool it has is turned off by name. It stops at a name it does not know, before it asks anything. A Codex older than the first one this was tried on is not started | `ai_codex.BAN`, `ai_program.check_version`, `ai_program.changed` |
| Whatever its tools are called, Codex is given no place to run a command or change a file | `ai_codex.NOWHERE` |
| An answer from Codex that came with the use of any tool is thrown away. rolecrawl asks it for no research, as it cannot be told which sites to leave alone | `ai_codex.read_answer`, `web` in `ai.PROVIDERS` |
| The AI's answer never names a file, a command or an address the code then uses | The [prompts checklist](checklists/prompts.md) |

### Misinformation (LLM09)

| Mitigation | Where |
|---|---|
| Research says to check anything you rely on | `roles.company_note` |
| A draft's claims are checked against your evidence before it is ready | `verify_claims.py`, `check_docs.py` |
| Calibration compares the AI's ratings with your choices | `calibrate.report` |

### Unbounded consumption (LLM10)

| Mitigation | Where |
|---|---|
| A limit on calls to the AI in a day, whichever it is: 400 unless you change it, and `0` turns it off. A call is counted before it is made. While the count cannot be saved, at most three calls go ahead uncounted | `max_calls_per_day`, checked in `llm.count_call` (`UNCOUNTED_LIMIT`) |
| A monthly budget, on the API backend only | `monthly_budget`, checked in `llm.within_budget` |
| A limit inside each research call: 50 turns on Claude Code. On the API, 12 requests, each with at most 10 searches and 10 fetches. On OpenAI and OpenRouter, 10 searches and pages together | `ai_claude_code.MAX_TURNS`, `llm.MOST_REQUESTS`, `max_uses` in `ai_anthropic.web_tools`, `max_tool_calls` in `ai_responses.request` |
| The whole time of a call is limited, with every try and wait in it, and so is the size of an answer | `ai_http.send`, `ai_http.hang_up`, `ai_http.whole` (`MOST`) |
| What may have been billed without an answer is counted, at the least it can have cost. After a fault of the AI's server a question is sent once more at most, and research never | `ai_http.known`, `ai_http.send` |
| Caps on each run | `max_reviews_per_run`, `max_research_per_run`, `research_minutes` |
| Time limits on each call | `timeout` in `llm.verdict`, `llm.research` and `draft.py` |
| Drafting, adding and new research each pause when the AI is out of reach for them. All pause until midnight once the day's limit is reached | `watch.Watcher.wait_for_claude`, `PAUSE` |
| Requests to a site are paced, and all the addresses of one job site count as one site | `web.wait_turn`, `pace.site_of`, `data/hosts.toml` |
| A body is read at most 64 KB at a time, and one over 50 MB is no answer | `connections.read_capped` (`MAX_BODY`), in `web.get` |
| An answer that takes over 120 seconds is none, a robots.txt included. That counts connecting, to every address that a name has. It counts the headers, and every redirect on the way to a page. The pauses between those do not count. Each site on the way has 120 seconds more for its robots.txt, so a page behind five redirects can take 14 minutes. Looking up a name, sending, and the first exchange of HTTPS each keep a limit of their own | `connections.Limit` (`ANSWER_SECONDS`), [decision 0028](decisions/0028-limits-on-what-a-site-sends.md) |
| For your own addresses, such as `notify_url`, the 120 seconds are for the body alone | `connections.in_time` |
| One advert that cannot be read, or one role that cannot be written, never stops the others. The log names its source | `sources.read_each`, `run.publish_each` |
| A CV file is read up to a limit: 50 MB, 40 pages and 10,000 words. Each part of a Word file is unpacked up to 20 MB. XML that declares a document type is refused, so no entity can grow or name another file. What kind of file it is comes from what it holds | `cv.read`, `cv._part`, `cv._Tree` |
| An advert's markup is read in one pass, and the first 200,000 characters of its text are kept. A page written to be slow to read costs no more than any other of its size | `listings.clean` (`MAX_ADVERT`), `careers_pages.ld_json`, `careers_pages.job_links` |
| A redirect's own body is closed unread | `web._WebRedirects` |

OWASP asks for a limit on "the number of requests a single source entity can make", and to "Set timeouts and throttle processing" ([LLM10](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md)). There is one daily count for everything, and none for each source ([Known gaps](#known-gaps)).

### Server-side request forgery

rolecrawl often runs on a home network. A fetch to an address a site chose can reach a device there.

| Mitigation | Where |
|---|---|
| Only http and https are fetched, and only from a host that is written plainly. One that hides its port, such as `%3A443` or `:+443`, is refused | `sites.is_web`, in `web.get` and `direct.status` |
| Only public addresses are connected to. Refused are private, loopback, link-local, shared (`100.64.0.0/10`), multicast, unspecified and reserved addresses. So are NAT64 (`64:ff9b::/96`, `64:ff9b:1::/48`) and 6to4 (`2002::/16`), which can stand for a private one | `connections.is_public` (`TRANSLATED`) |
| This computer's own addresses are refused, public ones too. So is its IPv6 network, where each device can have a public address: every one whose first 64 bits are the same | `connections.is_at_home` |
| The ports of other services, such as 22 for SSH and 25 for email, are never connected to. Browsers refuse the same ones ([Fetch](https://fetch.spec.whatwg.org/#port-blocking)). Nor is a port over 65535, as a system can read 65558 as 22 | `connections.REFUSED_PORTS`, in `connections.connect_public` |
| An IPv4 address written as IPv6 is checked as IPv4. OWASP: "Unmap or canonicalize an address to its native IPv4 form" ([cheat sheet](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md)) | `connections.is_public` |
| Every address a host resolves to is checked, and one that is not public refuses the whole fetch. The socket connects to an address from that same answer, so a second lookup cannot change it | `connections.connect_public`, through `GuardedHTTPConnection` and `GuardedHTTPSConnection` |
| HTTPS still checks the certificate against the host's name, not the address | `connections.GuardedHTTPSConnection` |
| The guard replaces a private function of Python's own (`_create_connection`), so a new Python could undo it. Tests hold it on every version CI runs | `GuardedConnections` in `tests/test_connections.py` |
| A redirect is checked as it connects, followed at most five times, and only to http or https | `web.OPENER` (`_WebRedirects`) |
| A status check follows no redirect, and is checked the same way | `connections.NO_REDIRECT_OPENER`, in `direct.status` |
| robots.txt is itself read under these rules. An older copy stands in for up to 30 days when the site cannot give one, and never for a private address | `web._robots_for` and `web._new_robots`, through `OPENER` |
| No proxy from the environment, and no FTP, file or data handler | `web.OPENER` and `connections.NO_REDIRECT_OPENER`, built without `build_opener` |
| robots.txt is followed for the address a fetch is given and for each one it redirects to, and requests to both are paced. A robots.txt that redirects to another site waits for its turn there too. A public API whose operator publishes it for others is read under its own terms instead, redirects included | `web.allowed`, `web.wait_turn`, `web._WebRedirects`; `documented_apis` in `data/hosts.toml` |
| An advert's link to LinkedIn, Indeed, Glassdoor or Levels.fyi is not opened, nor is a redirect to one. Research is blocked from reading them | `sites.NEVER_READ`, in `one_advert.advert`, `web._WebRedirects`, `ai_claude_code.CC_BLOCKED`, `ai_anthropic.web_tools` and `ai_responses.request` |
| A careers page's links are followed on the same host only | `careers_pages.careers_page` |

Outside the public-address rule, on purpose:

- `notify_url` and `heartbeat_url` are your own addresses, often on your home network. `web.get(polite=False)` opens them with the system's opener.
- `discover.registry` runs `git clone` on a fixed address in the code.
- An AI's own web search and fetch run in its program or on its maker's servers, not in rolecrawl.
- `ai_http.send` opens the address in an AI's row of `ai.PROVIDERS`, through the proxy your environment names.
- `run.reachable` opens a socket to a fixed address only to see whether the network is up, and sends nothing.

<a id="what-adding-an-advert-by-hand-adds"></a>

### Notes that start work

Moving a card into To draft starts a draft, and to Not applying moves a folder. A card you add in To add starts a fetch and the AI's review, light research and pay. Then the card itself goes to the bin. Moving a card back puts its CV and cover letter in the bin, or has its company researched again. Anything that can write the vault can do all of these.

| Mitigation | Where |
|---|---|
| A status changes only if it is still what the work expected | `draft.set_status` with `only_from` |
| A note still syncing is left alone | `SETTLE` in `watch.py` |
| A card you add is acted on only once it has been unchanged for 30 seconds, by the watcher's own clock | `STUB_SETTLE`, `watch.Watcher.stub_card` (in the code, `stub`) |
| One card is added at a time, in its own thread, and adding pauses when the AI is out of reach | `watch.Watcher.add_pool`, `watch.Watcher.wait_for_claude` |
| A card that meets a busy lock or a stop three times in a row fails, so its review is never repeated without end | `watch.BUSY_LIMIT`, `watch.Watcher.busy` |
| A card's advert link goes through the public-address rule and robots.txt like any fetch. Text pasted into it reaches the AI only as advert text | `add.add_advert`, `one_advert.advert`, `files.as_data` |
| Only a card that the watcher wrote down as added goes to the bin, unchanged since it was taken and with its role there. The role has to have all that was typed in it. So a note that something else sets to Added stays | `spent.take`, `watch.Watcher.spend` |
| A card that a sync tool brings back is not added, and paid for, again. Its link is known, and when its role is gone the card asks you first | `add.added_before`, `added` in `watch.json` ([decision 0048](decisions/0048-a-spent-card-goes-to-the-bin.md)) |
| An added advert puts a job board on the list that later runs read only if the board is on a supported ATS | `job_boards.add_companies` |
| Only fixed words are written back into a card you add, and a link to the role. The link's folder name comes from the advert and the AI's review, with the characters that could break a link or a property removed. Nothing can break its properties | `add.READ_PROBLEMS`, `watch.NO_LINK`, `watch.UNEXPECTED`, `watch.BUSY_TOO_LONG`, `files.UNSAFE`, the check in `draft.set_status` |
| A card you add is never taken for an old one-file role note, so it cannot stop every command | `roles.is_role_note`, `roles.is_stub` |
| A card that a sync tool, an old copy or rolecrawl itself moved back loses nothing. Two cases pass for you, and then the bin has what was taken away. A device can write the status alone, with a new time. Or a device that was offline took the card to Applied and back, and syncs within two minutes of the last move. Then the documents an employer may have go to the bin too | `cards.moved_back`, `cards.told` in `draft.set_status`, the marks of `binned.was_sent` ([decision 0042](decisions/0042-a-card-moved-back-undoes-the-work.md)) |
| Nothing in the vault is deleted, but for what waits in the bin once its days there are over | `roles.archive` moves; `restore.restore` brings back; `binned.put` moves an earlier draft or a card you added to the bin, or copies research there |
| The bin deletes only the files that `About this.txt` lists, one by one, in a folder that still has the name it was given. It never follows a link. A file name in that list cannot lead out of its folder, as only names found in the folder count | `binned._delete`, `binned._listed`, `binned._real_folder`; `NeverDeleted` in `tests/test_binned.py` |
| Drafting and adding stop at the day's limit of calls and, on the API, at the month's budget | `llm.count_call`, `llm.within_budget` |

### Building the tool

Almost all of rolecrawl is written by AI agents.

| Mitigation | Where |
|---|---|
| Every change has a tier, and a risky one needs an accepted design note | `scripts/check_change.py`, [Workflow](workflow.md) |
| A call to an AI never starts the checks, which would start more calls. Hooks are off in every call. The hook that runs the checks also exits when rolecrawl started the call. With `ROLECRAWL_NO_AI` set, as the tests set it, no call is made at all | `disableAllHooks` in `ai_claude_code.CC_SETTINGS`; `ROLECRAWL_HEADLESS` in `ai_program.ENV`, `ai_program.switched_off`, `.claude/hooks/check-before-stop.sh` |
| The verifier can run only the sandbox script | `.claude/hooks/only-the-sandbox.py` |
| Generated files cannot be edited by hand | `.claude/hooks/refuse-generated-edits.py` |
| Tests never use the network, an AI or your folders | `tests/__init__.py`, and `tests/no_network.py`, which fails a test that tries to reach another computer |
| No agent runs in GitHub Actions. It would read untrusted pages with the repository's token in reach | Project rule: no workflow in `.github/workflows/` starts one |
| The scheduled audits read outside pages and job boards, and their token can write issues. It can change no code. Text from outside reaches an issue only as a code span, on one line. No advert's text reaches one | `permissions` in `.github/workflows/audit.yml`, `code` in `scripts/audit.py` |

### State shared between processes

A run and the watcher are separate processes. Several files are read, changed and written by both.

| Mitigation | Where |
|---|---|
| A crash cannot leave a half-written state file or reviews file | `files.write_whole` writes a temporary file, then renames it. `saved_files.save_state` and `run.save_verdicts` use it |
| A crash or a full disk cannot leave a note empty. The repair writes only in the vault the settings name, and never over what a person typed | `vault_files.write_note` saves the text first, readable by you alone; `unfinished_notes.finish_writes` |
| One lock between processes, held only while files are read and written, and released by the system if a process ends | `saved_files.locked`, on `state.lock` in the state folder |
| One watcher, one run and one draft of a role at a time, on one computer. A draft cut off twice in a row is not paid for again. A draft that was killed is known by a lock the system released | `work_marks.start_work`, `work_marks.work_on` |
| Each shared state file is read, changed and written under that lock | `saved_files.update_state`, for the files in `saved_files.SHARED_STATE` |

<a id="known-gaps"></a>
<a id="gaps-in-todays-code"></a>

## 🚧 Known gaps

These are open. Nothing in the code prevents them.

| Gap | Risk | What limits it |
|---|---|---|
| A hostile advert could ask the AI to fetch an address, or make a web search, that holds what the research was sent. That is the advert's link, the job title, the employer's name and some or all of the advert's text. It is also the language your `locale` names and, in light research, your `country` and `personal_values` | Disclosure | Your evidence and about-you text are never sent to research that can read the web (`research.find_out`, `research.write_up`). Only the never-read sites are blocked (`sites.NEVER_READ`) |
| On a claude.ai sign-in, Claude Code adds your account's email address to every `claude -p`, research that reads the web included. It goes in a block tagged `userEmail`. This was observed on 2.1.353, and is not documented | Disclosure | No documented setting removes it without signing you out. The Anthropic API is sent only what `ai_anthropic.send` is given. Whether a call signed in with `CLAUDE_CODE_OAUTH_TOKEN` carries it is not known |
| A link or a redirect can lead a fetch to the outside IPv4 address of your own router. Its settings page may answer there, or a device that you opened to the internet. rolecrawl cannot know that address without asking somebody. Nor does it know another IPv6 network in your home, or the public address of the computer that its container runs on | Disclosure: the page is read as an advert, and the AI is sent it | The fetch signs in to nothing. The ports of other services stay closed to it (`connections.REFUSED_PORTS`) |
| The company research the AI wrote goes back into the draft's prompt. So a page the AI read can steer a draft | A stranger's page shapes a letter | The research stays inside a block it cannot close (`draft.outside`). Running the research in two steps narrows this and cannot remove it, as a letter draws on the company's profile |
| Each program that a command starts is passed the API key or token. Among them are the browser that prints PDFs, `git`, `pdftotext` and the notification program (`notify.desktop`). The `env` file reaches every command (`files.load_env`) | Disclosure | Only the names in the table of AIs are taken from the file, with Claude Code's token, and an exported value wins. Claude Code is given `CLAUDE_CODE_OAUTH_TOKEN` alone (`ai_claude_code.claude_env`). No AI's program is given the key of any AI (`ai_program.run`), and the prose check's Node is given none (`ai_program.environment`) |
| A private value your own files ask for can stand elsewhere in a draft's text, or in a style that is hard to see | A value goes where you did not mean it to | Only values your files ask for are filled in, and only as text (`render.fillable`). No check compares the place with where you use it. Keep in `secrets_file` only what an employer may see |
| A device or a sync server that can write the vault can use up the day's calls to the AI. Your own runs then have none left | Spend, and runs that stop | The day's limit stops every further call (`llm.count_call`). One card you add is handled at a time (`watch.Watcher.add_pool`) |
| Settings that an administrator put on the computer for Codex (`/etc/codex/`) still apply. An MCP server or a hook named there would start | A program that an advert might reach | They are your organisation's to set, and rolecrawl passes over none of them. An answer that came with a tool is thrown away (`ai_codex.read_answer`) |
| Two rolecrawl commands at the same moment, such as a run and the watcher, could both renew your sign-in to Codex | You are signed out of Codex | Inside one command, the first call goes alone (`ai_program.first_alone`). Nothing does that between two commands. In a trial with a stand-in for OpenAI, the new sign-in was saved all the same. What OpenAI does when it sees the old one twice is not known. It advises an API key for work done at the same time ([OpenAI](https://learn.chatgpt.com/docs/auth/ci-cd-auth)) |
| An answer from `claude` is read into memory with no limit on its size | The memory of the computer | It takes a `claude` command that is itself broken. Nothing you wrote is lost |
