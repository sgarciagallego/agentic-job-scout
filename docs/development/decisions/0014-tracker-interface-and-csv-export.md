<!-- Diátaxis: explanation -->
# 0014. One reader for the tracker, and a CSV export

## Status

Accepted, 2026-12-22

Accepted under the owner's delegation of 2026-12-22 to build to the recommendation wherever it is backed by evidence.

## Context

### The request and what is settled

This is workstream 4 of the quality plan, "tracker interface and CSV export". The owner asked whether the places rolecrawl writes to should be plugins: Obsidian, a CSV file, Google Sheets and so on. After discussion they settled these points:

- No plugin system, and no support for other platforms now.
- The code that writes the tracker sits behind one small internal interface, so that another destination could be added later without touching the pipeline.
- One new destination ships: a CSV export.
- Every choice is documented and backed by industry evidence, with sources in a form an agent reads quickly ([Sources](../sources.md)).

Standard library only, as ever: a dependency is Ask tier, and none is needed here.

### What the code does today

Every row was read on `main` at commit `433ffc2` (2026-12-22). The vault is not only where rolecrawl writes. It is also an input: a card the user drags is a status change the watcher acts on, and the pipeline reads its own notes back to know what it has already tracked.

| What | Where | Reads or writes | What a CSV could do with it |
|---|---|---|---|
| A new role's folder: `Index`, `Ad`, `Company`, `Application` | `publish.write_note`, through `publish.publish`, called by `run.run` and `add.add_advert` | Writes | Show the `Index` properties, once they are in the vault |
| Whether a role is tracked already, Archive included | `publish.known_roles` (the gate, in `run.py`), `publish.tracked_as` (`add.py`) | Reads every `Index` | Nothing: only the vault can answer |
| A status changed by the tool | `draft.set_status(..., only_from=...)`, from `watch.py`, `draft.generate`, `roles.restore` | Reads, then writes `status` | Show the status as it was at export |
| A status changed by the user: To add, Generate, Not applying | `watch.Watcher.card`, `watch.Watcher.stub_cards`, read through `liveness.frontmatter` | Reads: it starts work | Nothing: a CSV has no board to drag a card on, and nothing reads it back |
| `listing`, Open or Closed | `liveness.check`; `liveness.tracked_boards` reads `advert` | Reads and writes | Show the value |
| `advert_changed` | `changes.mark_tracked` | Reads and writes | Show the value |
| `research`, the `Company` and `Application` notes | `research.deep` and `draft.log`, through `research.write_if_changed`; `roles.refresh_documents`, which compares and writes itself | Writes | Show `research` only |
| Archive and restore | `roles.archive` (from `watch.Watcher.archive`), `roles.restore` | Moves folders | Say whether a role is archived |
| Cards you add | `roles.stubs`, `watch.Watcher.stub_cards` | Reads and writes | Nothing: a card is not a role |
| `## My notes`, which drafting reads | `draft.my_notes` | Reads | Nothing |
| The run note and `Status.md` | `publish.write_run_note`, `publish.write_status`, `publish.write_watcher_status` | Writes | Nothing |
| `Calibration.md` | `calibrate.report` reads every `Index`, Archive included; `calibrate.write` writes it | Reads and writes | Nothing |
| The base file, `job-tracker.css`, `.obsidian/types.json` | `tracker.main`, and `init` | Writes | Nothing |

Six functions loop over `roles.index_notes` and read properties of each `Index`. Three read several properties of every role, Archive included, and write nothing: `publish.known_roles`, `publish.tracked_as` and `calibrate.report`. Two read a few properties of each role in `Roles/` and then write that same note: `liveness.check` (`status`, `advert`, `listing`) and `changes.mark_tracked` (`status`, `advert`). One reads `advert` alone, in `Roles/`: `liveness.tracked_boards`. Each calls `liveness.frontmatter(text, key)`, which takes the text after `key: ` on the property's line and drops one optional double quote at each end. It does not decode a JSON escape such as `\"`, which `publish.frontmatter_block` writes.

The names: `publish.PROPERTIES` holds the 28 properties of an `Index`, in order. `names.py`'s docstring says a role property with no label of its own stays there, and `scripts/check_change.py` lists `PROPERTIES` in its `TABLES`, so each new entry needs its row in [Reference](../../reference.md#role-properties). The labels the board shows above a value are `tracker.COLUMN_NAMES`. They name 31 columns of the base file, formulas included, and give no label of its own to eight properties: `company`, `role`, `source`, `pay_min`, `pay_max`, `research`, `listing` and `tags`.

### How established practice keeps such a seam small

| Practice | What it says | Source |
|---|---|---|
| Ports and adapters | "A port identifies a purposeful conversation. There will typically be multiple adapters for any one port." Ports on the data side are swapped when "the conversation across the API should not change" | [Alistair Cockburn, Hexagonal architecture](https://alistair.cockburn.us/hexagonal-architecture/) |
| Ports and adapters, how many | "What exactly a port is [...] is largely a matter of taste" | The same |
| YAGNI | "Yagni only applies to capabilities built into the software to support a presumptive feature, it does not apply to effort to make the software easier to modify" | [Martin Fowler, Yagni](https://martinfowler.com/bliki/Yagni.html) |
| The wrong abstraction | "duplication is far cheaper than the wrong abstraction", and "prefer duplication over the wrong abstraction" | [Sandi Metz, The Wrong Abstraction](https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction) |
| Protocols against ABCs | ABCs "must be explicitly subclassed or registered"; a protocol is checked by structure ("static duck typing") | [PEP 544](https://raw.githubusercontent.com/python/peps/main/peps/pep-0544.rst) |
| Plugin systems | Three ways to discover plugins: naming convention, namespace packages, package metadata (entry points) | [PyPA, Creating and discovering plugins](https://packaging.python.org/en/latest/_sources/guides/creating-and-discovering-plugins.rst.txt) |

How comparable tools name and shape an export:

| Tool | What it does | Source |
|---|---|---|
| PowerShell | `Export` is an approved verb: "Encapsulates the primary input into a persistent data store, such as a file, or into an interchange format", paired with `Import`. `Export-Csv` overwrites "without warning" unless given `-NoClobber`, and its default encoding is `utf8NoBOM` | [Approved verbs](https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/docs-conceptual/developer/cmdlet/approved-verbs-for-windows-powershell-commands.md), [Export-Csv](https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/7.5/Microsoft.PowerShell.Utility/Export-Csv.md) |
| `docker export` | Writes to stdout; `-o`, `--output`: "Write to a file, instead of STDOUT" | [docker container export](https://raw.githubusercontent.com/docker/cli/master/docs/reference/commandline/container_export.md) |
| `sqlite3` | "Export to CSV": `.mode csv`, then `.once FILE`. "The output will be formatted as CSV per RFC 4180" | [SQLite CLI](https://sqlite.org/cli.html) |
| `jq` | `@csv` renders an array "with double quotes for strings, and quotes escaped by repetition" | [jq 1.8 manual](https://raw.githubusercontent.com/jqlang/jq/master/docs/content/manual/v1.8/manual.yml) |
| `gh` | No export command: list commands take `--json` with named fields, described as "JSON data exported from gh" | [gh help formatting](https://raw.githubusercontent.com/cli/cli/trunk/pkg/cmd/root/help_topic.go) |
| `kubectl` | `-o` names an output format (`-o json`, `-o custom-columns=…`), not a file | [kubectl reference](https://raw.githubusercontent.com/kubernetes/website/main/content/en/docs/reference/kubectl/_index.md) |
| clig.dev | `-o`, `--output`: "Output file. For example, `sort`, `gcc`". "If input or output is a file, support `-` to read from `stdin` or write to `stdout`" | [clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md) |

What the CSV format and the spreadsheets say:

| Source | What it says |
|---|---|
| [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180.txt) | Records end in CRLF; an optional header line; fields with line breaks, double quotes or commas "should be enclosed in double-quotes"; a quote inside is doubled. Its security section notes "private data may be shared via this format" |
| [Python `csv`](https://raw.githubusercontent.com/python/cpython/main/Doc/library/csv.rst) | The `excel` dialect; `lineterminator` "defaults to `'\r\n'`"; `QUOTE_MINIMAL` quotes only fields with special characters; a file "should be opened with `newline=''`" |
| [Microsoft, Opening CSV UTF-8 files correctly in Excel](https://support.microsoft.com/en-us/office/opening-csv-utf-8-files-correctly-in-excel-8a935af5-3416-4edd-ba7e-3dfd2bc4a032) | "You can open a CSV file encoded with UTF-8 normally if it was saved with BOM (Byte Order Mark)." Otherwise only through Data, Get Data, From Text/CSV |
| [LibreOffice help, Text Import](https://help.libreoffice.org/latest/en-US/text/shared/00/00000208.html) | The dialog asks for the "Character set". "Evaluate formulas" decides whether a value starting with `=` is a formula or text. It says nothing about a byte order mark |
| [Google, Import data sets and spreadsheets](https://support.google.com/docs/answer/40608?hl=en) | A separator choice. Nothing about encoding or a byte order mark |
| [Unicode FAQ, UTF-8 and the BOM](https://www.unicode.org/faq/utf_bom.html) | In UTF-8 a BOM is "only used as a signature", and "some recipients of UTF-8 encoded data do not expect a BOM" |
| [Python `codecs`](https://raw.githubusercontent.com/python/cpython/main/Doc/library/codecs.rst) | `utf-8-sig` writes the BOM and skips it on reading; "In UTF-8, the use of the BOM is discouraged and should generally be avoided" |
| [OWASP, CSV injection](https://raw.githubusercontent.com/OWASP/www-community/master/pages/attacks/CSV_Injection.md) | No cell may begin with `=`, `+`, `-`, `@`, a tab, a carriage return, a line feed, or full-width `＝`, `＋`, `－`, `＠`. One fix is to "Prepend each cell field with a single quote", with the separators and quotes handled too. Excel "may remove quotes or escape characters" when a file is saved and opened again |

How a property's text is read: Obsidian stores properties as YAML, and a list as one value a line, "preceded by a hyphen (-) and a space" ([Obsidian, Properties](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Properties.md)). YAML's double-quoted style "is a superset of the JSON string format", and inside a single-quoted scalar a quote is "repeated" ([YAML 1.2.2](https://raw.githubusercontent.com/yaml/yaml-spec/main/spec/1.2.2/spec.md)). Obsidian opens Markdown, Bases, Canvas, images, audio, video and PDF, and no CSV ([Obsidian, Accepted file formats](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/Accepted%20file%20formats.md)).

## Decision

### 1. Where the seam goes

The vault is rolecrawl's **system of record**: the only place a role's state lives, the only place a user changes it, and the input the watcher acts on. A CSV is a **copy** of that state at one moment, output only. So the interface is neither "a destination new roles are published to" nor a second tracker. It is "a format the current state of every role is written in".

We will not put the vault's writes behind an interface. Rows 2 to 13 of the table above exist because the vault is read back: a CSV could implement none of them, and a "destination" interface over publishing alone would be an adapter that pretends. Appending a row when a role is published would miss every status the user changes, every Closed listing and every archive, so the file would be wrong within a day. Cockburn's test is the conversation: the pipeline's conversation with the vault (record, read back, act on) has one adapter, and an export is a different conversation. Metz's warning applies to a second adapter forced into the first port. Fowler's distinction decides the rest: making the code easier to change is not YAGNI, building for a presumptive destination is.

What we build is two small pieces, one on each side:

| Piece | Module | What it is |
|---|---|---|
| `Role` | `publish.py`, beside `PROPERTIES` | A frozen dataclass: `index: Path`, `archived: bool`, `text: str` (the `Index` note's text). `name` is the folder's name (`roles.name_of`). `get(key)` returns `liveness.frontmatter(self.text, key)`, exactly what every reader uses today. `value(key)` returns the property as a person reads it (section 3); it is added with the export |
| `tracked_roles(cfg, archived=True)` | `publish.py` | An iterator of `Role`, one per `roles.index_notes(cfg, archived)`, in that order: `Roles/` by folder name, then `Archive/` by folder name. Each note is read when it is reached, so a caller that stops early reads no further, as `tracked_as` does today. `archived` is true when the note's folder is in `roles.archive_dir(cfg)`. A keyword argument `on_error: Callable[[Path, Exception], None] \| None = None` decides what happens when a note cannot be read (`OSError` or `UnicodeDecodeError`): None raises it, as every reader does today; a function is called with the note and the error, and the note is skipped. Only `export` passes one |
| `Format` | `export.py` (new) | A `typing.Protocol` with `suffix: str` and `render(self, roles: Sequence[Role], to_file: bool) -> bytes` |
| `Csv` | `export.py` | The one `Format`, with `suffix = ".csv"` |
| `FORMATS` | `export.py` | `FORMATS: dict[str, Format] = {"csv": Csv()}`. The annotation is what makes mypy strict check each entry against `Format` |
| `export(cfg, output) -> Written` | `export.py` | Reads `tracked_roles(cfg, on_error=...)`, renders with `FORMATS["csv"]`, and writes to stdout or a file (section 4). It prints nothing. It returns `Written`, a frozen dataclass of `path: Path \| None` (None for stdout), `roles: int`, `changed: bool` and `skipped: list[str]` (the folders of notes it could not read). It raises `export.ExportError(message)` for each refusal in section 4. `export.main` and `run.report_run` both call it, and each decides what to print |

The interface is named `Format` and not `Destination`, because that is what it is: kubectl's `-o json`, PowerShell's `Export-Csv` beside `Export-Clixml`, and sqlite3's `.mode csv` all treat an export's kind as a format. A `Protocol`, not an abstract base class, because a format needs no shared code and should not have to subclass anything (PEP 544); mypy strict, already in the checks, holds `FORMATS` to it.

**How a format is chosen.** There is one, so there is no option to choose it. A second format adds `--format NAME` to `export`, with `csv` the default, which is an additive change (clig.dev, Future-proofing).

**Stays Obsidian-only:** every row of the table except the reading of properties. Publishing, the gate's and `add`'s duplicate checks, every status change, the watcher, liveness, edited adverts, research and drafting notes, archive and restore, cards you add, the run note, `Status.md`, `Calibration.md` and the base file all keep writing the vault directly, as today.

**What the refactor moves.** `publish.known_roles`, `publish.tracked_as` and `calibrate.report` read through `tracked_roles` and `Role.get`. `liveness.check`, `liveness.tracked_boards` and `changes.mark_tracked` stay as they are. `publish.py` imports `liveness` at module level, so `liveness` importing `publish` would be a cycle. `changes.mark_tracked`, like `liveness.check`, reads a note and writes it back in one step, on `Roles/` only, which a read-only snapshot does not serve; moving it gains nothing the export needs. `PROPERTIES` stays in `publish.py`: moving it would make `check_change.py` report it as removed from `TABLES`, which is Ask tier, for no gain.

### 2. The CSV itself

| Choice | Decision | Why |
|---|---|---|
| Dialect | Python's `excel` dialect: comma, `"` as the quote, a quote inside doubled, `QUOTE_MINIMAL`, CRLF after every record including the last | RFC 4180 sections 2.1 to 2.7, and the dialect's defaults. Minimal quoting, not every field, so LibreOffice's "Format quoted field as text" never turns a number into text |
| Bytes | The whole file is built in memory with `csv.writer` over an `io.StringIO`, encoded as UTF-8, and written as bytes (to `sys.stdout.buffer` or a binary file) | The same bytes on every system: text mode on Windows would turn each CRLF into CR CR LF, which is why Python asks for `newline=''`. It also ignores the console's code page |
| Byte order mark | A file written by `--output` or by the setting starts with the UTF-8 BOM (`EF BB BF`). Stdout never does | Excel opens UTF-8 "normally" only with a BOM, by Microsoft's own page. A file is what a person opens in a spreadsheet. Stdout is for another program (clig.dev), and the Unicode FAQ and Python's `codecs` both warn that a BOM surprises readers that do not expect it. PowerShell 7 writes none by default, for the same audience. LibreOffice's and Google's pages are silent on the BOM |
| Header | One header line, then one row per role | RFC 4180 section 2.3 |
| Columns | The 28 keys of `publish.PROPERTIES`, in that order, then `archived` (`true` or `false`) and `folder` (the role's folder name). The two extra names are a tuple, `EXTRA`, in `export.py` | One name per thing: the keys are what Obsidian's properties panel shows, what [Role properties](../../reference.md#role-properties) lists, and what `check_change.py` already ties to the docs. The board's labels in `tracker.COLUMN_NAMES` are a display layer, leave eight properties without a label, and are renamed under decision 0009. `names.py`'s own rule sends role properties to `PROPERTIES`, so nothing moves into `names.py` |
| Rows | Every role, in `tracked_roles` order: `Roles/` by folder name, then `Archive/` by folder name. Cards you add are not roles and are left out. A folder without an `Index.md` is not a role | The same set `calibrate.report` reads. A role passed on is part of the search, and its `status` says Not applying |
| Values | `Role.value(key)`, as section 3 says. Dates stay `YYYY-MM-DD`, numbers stay digits, checkboxes stay `true` or `false`, and an empty property is an empty field | Exactly what the note holds, so the CSV never disagrees with the vault. ISO dates sort as text and every spreadsheet reads them |
| Pay | `pay_min`, `pay_max`, `pay_basis` and `pay_advertised` as four columns, a year, in the currency the user set. No currency column | They are the properties. The docs say whose currency it is |
| Text over several lines | Kept, with its line breaks, inside quotes | RFC 4180 section 2.6 allows it |
| Lists | The items joined with `; ` in one field | One row per role. Obsidian tags hold no spaces ([Obsidian, Tags](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Tags.md)), so `tags` is never ambiguous. A user's own list with `; ` in an item is the one lossy case, and the docs say so |

**Formula injection.** Advert text and Claude's answers reach `company`, `role`, `location` and others, so every field is hostile input. `export.safe_cell(text) -> str` puts one `'` in front of a value whose first character is `=`, `+`, `-`, `@`, a tab, a carriage return, a line feed, `＝`, `＋`, `－` or `＠`, which is OWASP's list in full. Separators and quotes are handled by `csv.writer`'s quoting, which OWASP also asks for. There is one exception: a whole value that is a plain number, `-?\d+(\.\d+)?`, is written as it is, because a number cannot run as a formula and `-5` stays a number. `-1+2` is not a plain number, so it gets the `'`.

What this does to a legitimate value: a title such as `@Home Engineer` or a company called `-ish` is written `'@Home Engineer` and `'-ish`. The spreadsheet shows the cell as text, and a script reading the CSV sees the `'`. That is the cost OWASP's fix carries, and the docs name it. OWASP's tab prefix was weighed and not chosen: the tab is invisible, so a reader cannot see that a value was changed, and OWASP itself notes it "remains part of the underlying data". OWASP's warning that Excel can drop the `'` when a file is saved again is one reason section 6 rules out reading a CSV back.

### 3. Reading a property's text

`Role.value(key)` reads the property's line in the note's frontmatter (the text before the first `\n---`, as `liveness.frontmatter` reads it):

1. A line `key: rest` with something in `rest`, stripped:
   - between double quotes: `json.loads` of it, as YAML's double-quoted style is a superset of JSON strings. If `json.loads` fails (a YAML-only escape), `Role.get(key)` instead;
   - between single quotes: the inside, with `''` made `'`, as YAML says;
   - otherwise `rest` as it is.
2. A line `key:` with nothing after it: the lines below that match `^\s+-\s?(.*)$`, each read by the rules of step 1, joined with `; `. None gives `""`.
3. No line for the key: `""`.

No YAML parser: the standard library has none, a dependency is Ask tier, and the pipeline already reads properties by line. `Role.get` keeps `liveness.frontmatter`'s rule unchanged, so nothing the pipeline does today reads a value differently.

### 4. The command

| Choice | Decision | Why |
|---|---|---|
| Name and help | `export`, in `cli.COMMANDS`: `"export": ("export", "main", "write every role as a CSV file, for a spreadsheet: {program} export -o ~/Documents/roles.csv")` | PowerShell's approved verb for writing into "an interchange format", and `docker export`'s and sqlite3's word. `gh` and `kubectl` have no export command, only output formats on other commands, which suits a tool whose commands return many kinds of record. rolecrawl has one kind here. `ui.parser("Write every role in the tracker as a CSV file, for a spreadsheet. The vault is never changed.", [f"{files.program()} export -o ~/Documents/roles.csv", f"{files.program()} export | head"])`. Every example uses a path outside the clone, as a relative one typed in the clone's folder is refused (below) |
| Where it goes | Stdout by default. `-o FILE`, `--output FILE` writes a file; `-o -` is stdout | clig.dev's standard flag and its rule for `-`; `docker export` does the same. kubectl's `-o` names a format, which clig.dev does not, so rolecrawl follows clig.dev |
| Overwriting | An existing file is replaced, as `Export-Csv` does by default. Two guards make that safe: the name must end in `.csv` (any case), so a slip cannot replace `config.toml` or a note; and a file whose bytes would not change is left alone | clig.dev's "mild" level: no question asked. Leaving an unchanged file alone keeps a sync tool from making a revision |
| How it writes | `tempfile.mkstemp` in the target's folder, the bytes written and flushed, then `files.replace` onto the target. A failure removes the temporary file | Nobody, a spreadsheet or a sync tool, ever reads half a file. `mkstemp` makes the file "readable and writable only by the creating user ID". `files.replace` already waits for a file Windows holds open |
| What it prints | With a file: `ui.ok("Wrote N roles to PATH")` by its short path, or `ui.ok("PATH is already up to date")`. With stdout: the CSV and nothing else on stdout. Each folder in `Written.skipped` gets one `ui.warn("Left out FOLDER: its Index note could not be read", stream=sys.stderr)`, and the exit code stays 0. All of it is printed by `export.main`, never by `export.export` | The terminal output standard: say what changed, by its short path; a result on stdout on its own. When decision 0003 merges, the second of the two pull requests to land adds `export` to 0003's table: the CSV, or with `--output` the path, is the result on stdout, and the line goes to stderr |
| No roles | The header alone, exit 0 | An empty search is not an error |
| A broken pipe | `export -o - | head` stops quietly with exit 1, by the pattern in [Python's note on SIGPIPE](https://raw.githubusercontent.com/python/cpython/main/Doc/library/signal.rst) | Python's documented handling |
| Other options | None. `--output` goes in `names.COMMAND_LINE_ONLY` as `"export": ("--output",)`, as the board has no way to do it | Fewer options; the test that holds every option to `NAMES` or `COMMAND_LINE_ONLY` passes |

Exit codes, as [Terminal output](../terminal-output.md#errors-and-exit-codes) sets them:

| Code | When |
|---|---|
| 0 | Written, or already up to date, including the header alone |
| 1 | Stopped with a message (below), or stdout closed early |
| 2 | The command line was wrong |
| 130 | Ctrl+C |

The messages, each stopped with `sys.exit`, each with its row in [Running and fixing it](../../operations.md#fixing-it):

| When | Message |
|---|---|
| The name does not end in `.csv` | `PATH is not a .csv file name. Give a name that ends in .csv, such as ~/Documents/roles.csv.` |
| The path is inside `files.SHIPPED` (the package's own folder, in a clone or an install), or, in a clone (where `files.ROOT / "rolecrawl"` is a file), inside `files.ROOT` | `PATH is inside rolecrawl's own folder, which holds only its code. Give a path outside it, such as ~/Documents/roles.csv.` |
| The folder does not exist | `The folder FOLDER does not exist. Create it, or give a path in a folder that does.` |
| The path is a folder | `PATH is a folder. Give a file name that ends in .csv.` |
| Windows still holds the file after `files.replace`'s wait | `PATH is open in another program, such as a spreadsheet. Close it and run {program} export again.` |
| Any other error writing it | `PATH could not be written: REASON.` with the system's reason |
| No roles folder | `No roles folder at PATH. Check vault and tracker_folder in config.toml.` |

A relative `--output` is taken from the current folder. `PATH` is resolved first, so a symbolic link's target is the file replaced. The folder is never created: a missing one is more likely a typing slip than a request.

**The setting.** One setting, `tracker_csv_file`, in the "Files and folders" group: a path, default `""` (off). When it is set, every run that reaches `run.report_run` rewrites that file through `export.export`, right after `roles.refresh_documents`, including a run that adds no role, since `listing` and `advert_changed` may still have changed. `run --dry-run` and `run --no-review` never reach `report_run`, so they never write it. `add` and the watcher do not write it, so the file is as fresh as the last run; `./rolecrawl export` gives a copy now. `report_run` calls it inside `try`/`except (export.ExportError, OSError) as e`, and on either logs one warning, `log.warning("could not write the CSV copy to %s: %s", path, e)`, then carries on with `prune`, `notify`, `write_status` and the heartbeat as before: the file is a copy and the vault is safe. A skipped note is logged the same way, once each. Nothing else is printed. `settings.problems()` refuses a value that is not a full path after `~` (a timed run's working folder varies), does not end in `.csv`, or is a path `export` refuses as rolecrawl's own folder, with these messages:

| When | Message |
|---|---|
| Not a full path | `tracker_csv_file: give a full path, such as ~/Documents/roles.csv. A timed run starts in a folder you do not choose.` |
| Not `.csv` | `tracker_csv_file: give a file name that ends in .csv, such as ~/Documents/roles.csv.` |
| Inside rolecrawl's own folder | `tracker_csv_file: this is inside rolecrawl's own folder, which holds only its code. Give a path outside it, such as ~/Documents/roles.csv.` |

 `init` does not ask for it: it is off by default and optional, like `secrets_file` and `notify_url`, which `init` does not ask either.

Both the command and the setting make their pull requests Ask tier under `check_change.py`: `export` is a new entry in `COMMANDS`, and `tracker_csv_file` a new entry in `SETTINGS`. This note is the design note for both.

### 5. Privacy and safety

**What the file holds.** For every role, Archive included: the employer, the title, the advert's link and job board, the location, the pay, Claude's ratings, the status and every date of the user's progress, and what the user typed in `contact` (another person's name), `referral` and `why_not` (their own reasons). It holds none of the evidence, the CV, the drafts, the `Company` and `Application` notes, any note's body, or the settings.

**Where it may go.** Anywhere ending in `.csv`, except inside rolecrawl's own folder, which AGENTS.md keeps for the code. One function, `export.own_folder(path) -> bool`, decides that by the rule in section 4's messages table, and both the command and `settings.problems()` call it. The vault is allowed: it already holds every one of these values. Obsidian does not show a `.csv` file, though a sync tool copies it like any file, so the docs suggest a folder outside the vault, such as `~/Documents`. Stdout goes wherever the user sends it.

**Permissions.** On Linux and macOS the file is created `0600` by `mkstemp`, and stays `0600` after `files.replace`, even where an older copy was readable by others. When the bytes match and the file is left alone, `os.chmod(path, 0o600)` is still applied, so a copy the user made readable by others is closed again. On Windows it takes its folder's permissions, as every file rolecrawl writes does.

**The threat model gains these rows** in the pull request that builds the command:

| Section | Row |
|---|---|
| Improper output handling (LLM05) | Advert text and Claude's answers in a CSV cannot start a formula: a cell starting with `=`, `+`, `-`, `@`, a tab, a line break or their full-width forms gets a `'` first. `export.safe_cell` |
| Sensitive information disclosure (LLM02) | The CSV export is written only when asked, by `export` or by `tracker_csv_file`, readable only by you, never into rolecrawl's own folder. `export.export`, `tempfile.mkstemp`, `settings.problems` |
| Assets | The CSV export: every tracked role, your progress and what you typed in `contact`, `referral` and `why_not`. Wherever `--output` or `tracker_csv_file` puts it |

### 6. What is not being built

| Not built | Why | What it would take later |
|---|---|---|
| A plugin system | One format exists. Discovery by naming convention, namespace packages or entry points (PyPA's three ways) is code for a presumptive feature, which YAGNI rules out, and loading code by name widens the supply chain the threat model guards | A design note, and a decision on which of PyPA's three ways, once there are formats nobody wants in the package itself |
| Google Sheets | It needs OAuth, Google's API over the network, a dependency or a hand-written client, and sends personal data to a third party. Each is Ask tier on its own (dependency, fetching, personal data). The user can already import the CSV through Google's own File, Import | A design note through the fetching and personal-data checklists, and a different interface: a sheet is not a file of bytes, so it would not be a `Format` |
| Import from CSV | The vault is the record. A file edited in a spreadsheet and read back would be a second record with no rule for which wins, and OWASP warns Excel may drop the `'` on saving, which would bring formulas into the notes | A design note on conflicts, and the same injection rules for notes |
| Two-way sync | The same, every time it runs. The user's own sync tools already carry the vault between devices | A system-of-record port: every row of the table in the Context, with a second adapter for it. A design note |
| `--format`, `--json`, columns to choose | One format, one set of columns, no request for more | Another `Format` in `FORMATS`, and `--format` on `export` (section 1). A new option is a feat across `export.py` and `names.py`, so Ask, with a short note |

Adding a file format later touches `export.py` (a class and an entry in `FORMATS`), `names.py` (`--format` in `COMMAND_LINE_ONLY`), the tests and the docs. Nothing in `run.py`, `add.py`, `watch.py`, `draft.py` or `publish.py` changes. That is the owner's "without touching the pipeline".

### 7. The pull requests

Each merges on its own, in this order. Tiers are what `scripts/check_change.py` gives. The verifier runs each changed command through `scripts/sandboxed.sh`, and the reviewer reads each diff against its criteria.

**A. `refactor(publish): read every role's properties through one reader`.** `publish.py`, `calibrate.py`, `tests/test_publish.py`, `tests/test_calibrate.py`. Show: a refactor, no table, schema or Ask path changes. No docs a user reads change; the body says so. Checklists: vault writes.

- [ ] The pinning tests land first, in their own commit, and pass on `main` before any code moves. On a fixture vault in the tests' folder (roles in `Roles/` and `Archive/`, a company with a quote and a backslash, a title with a comma, an empty `posted`, a user-edited single-quoted `contact`, a card you add), they record: the set `known_roles` returns, `tracked_as` for a match by link, by company and title and by folder name, and for no match, the text of `calibrate.report`, and the SHA-256 of every file in the vault after `publish.publish`, `draft.set_status`, `liveness.check` and `changes.mark_tracked` have each run.
- [ ] After the change, every recorded result and every hash is the same.
- [ ] `publish.Role` and `publish.tracked_roles` exist as section 1 says. `Role.get(key)` equals `liveness.frontmatter(text, key)` for every key of `PROPERTIES` on every fixture note.
- [ ] `tracked_roles` reads lazily: a test with an unreadable note after the match shows `tracked_as` returns the match without raising, as today.
- [ ] `known_roles`, `tracked_as` and `calibrate.report` loop over `tracked_roles`. `liveness.tracked_boards` and `PROPERTIES` are unchanged.
- [ ] `pre-commit run --all-files` passes; `check_change.py` says Show.

**B. `feat(export): write every role to a CSV file for a spreadsheet`.** `export.py` (new), `publish.py` (`Role.value`), `cli.py`, `names.py`, `tests/test_export.py`, `tests/test_publish.py`, `docs/reference.md`, `docs/operations.md`, `docs/how-it-works.md`, `docs/development/threat-model.md`, the README. Ask: it adds `export` to `COMMANDS`, is a feat across modules, and changes a page in `docs/development/`. The body links this note. Checklists: terminal output, personal data, documentation, vault writes (it reads the vault and must write nothing there).

- [ ] `./rolecrawl export` writes the CSV to stdout and nothing else on stdout; `-o -` does the same; `-o FILE` writes the file and says so by its short path. A byte-for-byte fixture pins one export of the fixture vault.
- [ ] The header is the keys of `PROPERTIES` then `archived` and `folder`; a test builds the expected header from `PROPERTIES`, so a new property reaches the CSV without editing the test.
- [ ] Records end in CRLF on every system; the file starts with `EF BB BF`; stdout never does.
- [ ] Rows are `Roles/` then `Archive/`, each by folder name; cards you add and folders without `Index.md` are left out; `archived` is right for each.
- [ ] `Role.value` decodes JSON escapes in double quotes, `''` in single quotes, falls back to `Role.get` on an escape JSON refuses, joins a list with `; `, and gives `""` for a missing or empty property. One test per rule.
- [ ] `safe_cell`: each of `=`, `+`, `-`, `@`, tab, CR, LF, `＝`, `＋`, `－`, `＠` at the start gets a `'`; `-5`, `60000` and `2.5` do not; `-1+2` and `@Home Engineer` do; a value with a comma, a quote or a line break is quoted by RFC 4180, and OWASP's two examples come out safe.
- [ ] Each message in section 4 is tested: a name without `.csv`, a path in `files.SHIPPED` and, in a clone, in `files.ROOT`, a missing folder, a folder as the path, a held file (with `files.replace` faked to raise `PermissionError` on Windows), a write error, no roles folder. Each exits 1 and leaves no temporary file.
- [ ] An export whose bytes match the file leaves it untouched (same `st_mtime_ns`) and says it is up to date.
- [ ] On POSIX the file is `0600`: when it is new, when it replaces a `0644` one, and when a `0644` one with the same bytes is left alone.
- [ ] A closed stdout exits 1 with no traceback.
- [ ] Every file in the fixture vault has the same SHA-256 after an export, and nothing is written in the project folder.
- [ ] A note that cannot be read is left out with one warning on stderr naming its folder, the rest are exported, and the exit code is 0. With `on_error` left None, `tracked_roles` still raises, as PR A pinned.
- [ ] A relative path typed in the clone's folder, such as `-o roles.csv`, is refused as rolecrawl's own folder; the examples in `--help` and `COMMANDS` use `~/Documents/roles.csv`.
- [ ] `export --help` writes nothing; `names.COMMAND_LINE_ONLY["export"]` is `("--output",)`; the documentation tests pass.
- [ ] Docs: Reference's Commands table gains a row for `./rolecrawl export` and one for `./rolecrawl export --output FILE` (`-o FILE`, or `-` for stdout), naming `--output` literally, as the documentation test reads only `--` options, and a "CSV export" section with the columns, the dialect, the BOM, the `'` rule and what it does to `@Home Engineer`. Running and fixing it gains a how-to, "Export your roles to a spreadsheet" (Excel, LibreOffice, Google Sheets: open or import the file), and a row for each message. How it works gains a short section: the CSV is a copy of the vault, never read back. The README's daily use gains one line. The threat model gains the rows in section 5.

**C. `feat(run): keep a CSV copy of every role after each run`.** `settings.py`, the rebuilt `config.example.toml` and `config.schema.json`, `run.py`, `export.py`, `tests/test_settings.py`, `tests/test_run.py`, `tests/test_export.py`, `docs/configuration.md`, `docs/reference.md`, `docs/operations.md`. Ask: it adds `tracker_csv_file` to `SETTINGS`. The body links this note. Checklists: settings, personal data, documentation.

- [ ] `tracker_csv_file` is in `SETTINGS` with type path, default `""`, group "Files and folders", and is expanded in `settings.resolve`. The template and schema are rebuilt by `scripts/build_reference.py`.
- [ ] `settings.problems()` refuses a relative path, a name without `.csv` and a path `export.own_folder` refuses, each with its message from section 4. Tested on raw contents.
- [ ] Unset, a run writes no CSV. Set, every run that reaches `report_run` writes it after `roles.refresh_documents`, a run that adds no role included; `--dry-run` and `--no-review` do not.
- [ ] A write that fails (an `ExportError` or an `OSError`, each faked) logs one warning and the run finishes with its usual exit code, its `Status.md` line and its heartbeat. A run prints nothing about the CSV.
- [ ] A run whose roles did not change leaves the file untouched.
- [ ] Docs: Configuration gains the row; Reference's Files gains the file where the setting puts it; Running and fixing it says how to keep a copy up to date, that it is as fresh as the last run, and gains a row for each of the three settings messages and for the warning in `pipeline.log`.

## Consequences

- **Easier:** another file format is one class and one dictionary entry, with no change to the pipeline. Every read of many properties goes through one reader, so the next one does not add a seventh loop. The user can open their search in any spreadsheet, or pipe it to another program.
- **Harder:** two ways to see the same data. The CSV goes stale as soon as a card moves; the docs say it is a copy, and the setting rewrites it each run. A value that starts with `=`, `+`, `-` or `@` reads with a `'` in front.
- **Not a breaking change.** Nothing moves; nothing a user has changes; no `init` step. Pull requests B and C are each a minor release.
- **The owner's wording, read for its purpose.** "The code that writes the tracker sits behind one small internal interface" is met by the reader and `Format`, not by wrapping the vault's writes: the evidence above says an interface over writes with one honest adapter is the wrong abstraction, and the owner's purpose, a destination added without touching the pipeline, holds.
- **Not sourced:** how Google Sheets reads a UTF-8 file and whether a BOM matters there, and how LibreOffice treats a BOM. Neither vendor's page says. Nobody working on the project has Excel to hand, so the BOM rests on Microsoft's page. Before B's how-to is final, the owner opens the fixture file in LibreOffice and Google Sheets once; if either shows the BOM as a character, the how-to says so, and the decision stands for Excel.
- **The docs gain** what section 7 lists for B and C, and [Sources](../sources.md) gains the sources above.
