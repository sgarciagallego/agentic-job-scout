<!-- Diátaxis: reference -->
[Guides](README.md) › [Get started](README.md#get-started) · 5 minutes to read

# Your files

Every file that is yours to write or change, where it is, and how to open it. rolecrawl keeps files of its own too, which need nothing from you: those are in [Files and folders](files.md).

<a id="where-they-are"></a>

## 📁 Where they are

Unless you chose other places, all of them are in your home folder:

```text
Career/
├── Evidence.md            what you have done, which every rating and letter rests on
├── Master CV.html         all you might put on a CV
└── fonts/                 fonts of your own, if you use any
Notes/                     your vault: the folder that you open in Obsidian
└── Job search/
    ├── Tracker.base       the board
    └── Roles/             a folder for each job, with its notes, CV and letter
.config/rolecrawl/         your settings. On Windows: %APPDATA%\rolecrawl\
├── config.toml            every setting
└── env                    the key of your AI, if it needs one
```

`rolecrawl status` prints where your settings and the board are. For the evidence and the master CV, look at `evidence_file` and `master_cv` in `config.toml`.

On a server, they are in [the folders beside `compose.yaml`](deployment.md#folders).

<a id="what-each-one-is-for"></a>

## 📇 What each one is for

| File | What you write in it | Who makes it | The setting that moves it |
|---|---|---|---|
| `Evidence.md` | What you did, with numbers, and what you have never used | Setup, from your CV | `evidence_file` |
| `Master CV.html` | Your whole CV. Each draft takes from it what fits the job | Setup, from a template | `master_cv` |
| `config.toml` | What you look for, and how you want it done | Setup, from your answers | `ROLECRAWL_HOME`, [a variable](commands.md#environment-variables) |
| `env` | [The key](files.md#the-key-file) of an AI that you pay by use | Setup, when you give it a key | The same |
| `Tracker.base` | Nothing: you move the cards on it | Setup | `vault` and `tracker_folder` |

[Your evidence and your master CV](evidence-and-master-cv.md) says how to fill in the first two, and [Configuration](configuration.md) has every setting.

### Files that you may add

rolecrawl works without these:

| File | What it does | Where it goes |
|---|---|---|
| A voice profile, samples of your writing, your own rules | Every draft follows them | Anywhere. List them in `writing_guides` |
| A logo or a photo | It stands at the top of your CV and letters | Beside `Master CV.html`. Name it in `logo` or `photo` |
| Fonts | Your CV and letters are printed in them | In `fonts/`, beside `Master CV.html` |
| Private values, such as a password for your portfolio | They are filled in when a PDF is made | Anywhere private. Name the file in `secrets_file` |
| A script that looks for signs of AI writing | It checks each letter | Anywhere. Name it in [`prose_check`](configuration.md#checks-on-your-cv-and-cover-letter) |
| Your own copies of the prompts and lists | They are used in place of the shipped ones | `prompts/`, `data/` and `templates/`, beside `config.toml` |
| Job boards that you [add by their name](what-it-looks-for.md#add-a-job-board-by-its-name) | Each run reads them, with those it found itself | `~/.local/share/rolecrawl/companies.json`, or `%LOCALAPPDATA%\rolecrawl\data\companies.json` |

[Your CV in your own look](your-cv.md) has the steps for logos and fonts, and [Customising](customising.md) those for prompts and lists.

Two more settings choose where rolecrawl puts what it makes for you. `documents_dir` keeps each CV and letter out of your vault, and `tracker_csv_file` writes [a spreadsheet of your jobs](look-back.md#keep-the-spreadsheet-up-to-date).

### In the notes of a job

Each job has a folder in `Roles/`. You can write anywhere in its notes, and these places are made for it:

| Where | What to write | What happens with it |
|---|---|---|
| `motivation`, at the top of `Index` | Why you want this job, in a rough sentence | The letter puts it before any other reason |
| `dealbreaker`, beside it | Why you turned the job down | [The report on ratings](look-back.md#calibration) counts it |
| `applied`, beside it | The day you applied, if it is wrong or missing | The **Applied** view sorts by it |
| "My notes", in `Index` | What to say or to leave out | The next draft reads it |
| The two HTML files | Your own words, in the CV or the letter | [The PDF is made again](applications.md#change-it) |

<a id="open-a-file"></a>

## 🔧 Open a file

| File | Open it with |
|---|---|
| Notes on jobs, and the board | Obsidian |
| `Evidence.md`, `config.toml`, `env` | Any text editor, such as Notepad on Windows or TextEdit on a Mac |
| `Master CV.html`, and the HTML of a draft | A text editor that shows code, such as [Visual Studio Code](https://code.visualstudio.com), which is free |

A double-click opens an HTML file in your browser, where you can read it and not change it. TextEdit shows it as a finished page as well, until you [tell it to show the code](https://support.apple.com/guide/textedit/work-with-html-documents-txted0b6cd61/mac). Never use Word for any of them, as it saves its own format.

<a id="open-your-settings"></a>

### Open your settings

The folder of `config.toml` is hidden, so type the line for your system in a terminal:

| System | Type |
|---|---|
| Linux | `xdg-open ~/.config/rolecrawl/config.toml` |
| macOS | `open -t ~/.config/rolecrawl/config.toml` |
| Windows, in PowerShell | `notepad "$env:APPDATA\rolecrawl\config.toml"` |

To see the folder itself, or another hidden one:

- **On Linux,** type `xdg-open` and its path, such as `xdg-open ~/.config/rolecrawl`.
- **On macOS,** choose **Go**, **Go to Folder** in Finder, and type its path, `~/.config/rolecrawl`.
- **On Windows,** press `Windows`+`R`, and type its path, `%APPDATA%\rolecrawl`.

<a id="after-you-change-one"></a>

## ✅ After you change one

Save it, and run `rolecrawl doctor`. It checks your settings, your evidence, your master CV and your own copies of prompts and lists, and says how to mend a mistake. For a logo, a photo or a font, run `rolecrawl preview`.

| You changed | It counts from |
|---|---|
| `Evidence.md` | The next advert that the AI rates, and the next draft |
| `Master CV.html` | The next draft. `rolecrawl preview` shows it at once |
| `config.toml` | The next run. The watcher, which acts on your cards, reads it again within seconds |
| A note of a job | The next draft of that job |

Jobs that are on your board stay there, with the ratings they have. An advert that was left out can be [reviewed again](add-an-advert.md#review-a-role-again).

<a id="what-rolecrawl-does-with-them"></a>

## 🛟 What rolecrawl does with them

- **`Evidence.md` and `Master CV.html`** are never changed once you have filled them in. A draft is made from a copy.
- **`config.toml`** changes only when you run `rolecrawl init`. When your answers change, the file from before stays beside it, as `config.toml.<date>-<time>.bak`.
- **What you type in a note** is kept, even when the rest of the note is written again.
- **An update** touches none of them, and neither does removing rolecrawl.

To keep them safe, copy the three folders at the top of this page to somewhere else now and then. [Back up and restore](operations.md#back-up-and-restore) has the few others that are worth a copy.

---

[All guides](README.md)
