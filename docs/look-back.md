<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 3 minutes to read

# Looking back

See every role in a spreadsheet, or how well your AI assistant's ratings match what you decided. Both only read your vault, so neither changes the board.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="export-your-roles-to-a-spreadsheet"></a>
<a id="see-every-role-in-a-spreadsheet"></a>

## 📤 See every role in a spreadsheet

```sh
./rolecrawl export --output ~/Documents/roles.csv
```

The file has a row for each role, those in `Archive/` too, as they are at that moment. Run it again for a newer copy.

| Program | How to open it |
|---|---|
| Excel | Open the file. If everything is in one column, use Data, From Text/CSV, and choose Comma |
| LibreOffice Calc | Open the file, and choose "Unicode (UTF-8)" and the comma |
| Google Sheets | Choose File, Import, Upload |

It has each role's link, pay, ratings, status and dates, and what you typed in `motivation` and `dealbreaker`. Nothing from your CV or your drafts is in it.

Older notes also give it `contact` and `referral`, which may name other people. So keep it in a folder that others cannot read, and out of your vault, where Obsidian does not show it.

[CSV export](files.md#csv-export) lists every column.

### Keep the spreadsheet up to date

Name the file in `config.toml`, by its full path, and each run writes it again when it ends:

```toml
tracker_csv_file = "~/Documents/roles.csv"
```

A card that you move shows there after the next run.

### Give it to another program

Without `--output`, the rows go to the program after the `|`:

```sh
./rolecrawl export | head
```

<a id="calibration"></a>
<a id="compare-the-ratings-with-your-decisions"></a>

## 📊 Compare the ratings with your decisions

```sh
./rolecrawl calibrate
```

It prints a report, and changes nothing. Run it once you have turned some roles down with a reason in `dealbreaker`, as it gives a rate from five roles up:

| It answers | What you can do about it |
|---|---|
| How often did you go ahead with what the AI rated well? | Correct your `Evidence.md`, which every advert is held against |
| Do you turn down most Medium fits? | Set `tracker_min_fit` to High |
| Do better ratings get more interviews? | Trust them more, or less |
| Which gaps rule out most adverts? | Learn one, or look at whether a rule is wrong |
| Which rules would have dropped the roles you added yourself? | Loosen a rule that keeps coming up |

A role that you had drafted counts as one you went ahead with. If the ratings of a company's values are off, change `personal_values` in `config.toml`.

---

**Next:** [What rolecrawl looks for](what-it-looks-for.md) · [All guides](README.md)
