<!-- Diátaxis: explanation -->
# 0014. One reader for the tracker, and a CSV export

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

Users may want their roles in a spreadsheet, or in another place. Yet the vault is more than a place that rolecrawl writes to. It is where the user moves a card, and what rolecrawl reads to know what they decided.

What limits the design:

- **The standard library only,** and no support for platforms other than Obsidian.
- **Every value may come from a stranger's advert.** A spreadsheet can run a value that starts like a formula ([OWASP, CSV injection](https://raw.githubusercontent.com/OWASP/www-community/master/pages/attacks/CSV_Injection.md)).

Established practice warns against an interface with one real user: "duplication is far cheaper than the wrong abstraction" ([Sandi Metz](https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction)). But YAGNI "does not apply to effort to make the software easier to modify" ([Martin Fowler](https://martinfowler.com/bliki/Yagni.html)).

## 🎯 Decision

We will keep the vault as the only record, and export copies of it.

- **`rolecrawl export` writes every role to a CSV file.** `tracker_csv_file` refreshes the file after each run.
- **A small interface, `export.Format`, stands between the roles and the file.** It is called Format, not Destination, because it is one form of the same record.
- **Code that reads many properties goes through `publish.tracked_roles`.** Writing to the vault gets no interface. Two readers keep their own reading. `liveness.py` does because `publish.py` imports it, and the reverse would be a cycle. `changes.mark_tracked` does because it reads and writes a note in one step.
- **The columns are the keys in `publish.PROPERTIES`.** The board's labels are only a display layer, and some properties have none.
- **Each cell is made safe for a spreadsheet:** a value that starts like a formula gets a `'` in front.
- **A file is built as bytes, and starts with a byte order mark.** The bytes are then the same on every system, as text mode on Windows would turn CR LF into CR CR LF. stdout gets no mark, because another program reads it.

[The board and the watcher](../board-and-watcher.md#the-csv-export) describes the export, and [Reference](../../reference.md#csv-export) gives its columns.

We rejected:

- **An interface over the vault's writes.** A CSV cannot carry a dragged card, a duplicate check or a move to the archive.
- **Plugins.** One format exists, and loading code by name widens the supply chain.
- **Google Sheets.** It needs OAuth, Google's API and a client, and sends personal data to a third party. The user can import the CSV there.
- **Reading a CSV back.** It would be a second record, with no rule for which one wins.
- **Two-way sync.** It has the same fault. It would also need a second version of everything that reads or writes the vault, and a design note.
- **Adding a row when a role is published.** It would miss every status the user changes later.
- **OWASP's tab in front of a formula.** A reader cannot see it, so cannot tell that the value changed.
- **Options for the format or the columns,** until there is a second format.

## 📈 Consequences

- Another file format is one class and one entry in `FORMATS`, with no change to the pipeline. A destination that is not a file needs a different interface.
- The copy is out of date as soon as a card moves.
- A value that starts with `=`, `+`, `-` or `@` shows a `'` in front, unless it is a plain number.
- The byte order mark rests on Microsoft's page, not on a test in Excel. Google's and LibreOffice's pages do not mention it.
