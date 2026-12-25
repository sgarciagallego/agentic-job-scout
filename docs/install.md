<!-- Diátaxis: how-to -->
[Guides](README.md) › [Get started](README.md#get-started) · 6 minutes to read

# Installing rolecrawl

Every step for Linux, macOS and Windows, from nothing to the first question of the setup. The [README](../README.md#quick-start) has the short form.

<a id="choose-a-way"></a>

## 🧭 Choose a way

| Way | Choose it when | It needs |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | You want the simplest one | Nothing first: it brings its own Python and leaves yours alone |
| [pipx](#with-pipx) | You use pipx already | Python 3.12 or later |
| [A clone](#from-a-clone) | You want to read or change the code | Python 3.12 or later, and Git |
| [A container](deployment.md) | It will run on a server that is always on | Docker or Podman |

The steps below use uv. With uv or pipx, the command is `rolecrawl`. Many pages here are written for a clone, as `./rolecrawl`: type `rolecrawl` for that.

rolecrawl needs an AI, and [Choosing an AI](choosing-an-ai.md) compares them. Step 3 has the two that work on a plan: Claude Code for Claude, and Codex for ChatGPT. For one with a key, or on your own computer, leave step 3 out. Setup asks which AI you use, and for its key. Claude with a key also needs [one more package](operations.md#use-claude-with-a-key).

<a id="install-on-linux"></a>

## 🐧 Install on Linux

1. Install uv. On Fedora:

   ```sh
   sudo dnf install uv
   ```

   Elsewhere, use [uv's own installer](https://docs.astral.sh/uv/getting-started/installation/). Then open a new terminal.
2. Install rolecrawl:

   ```sh
   uv tool install rolecrawl
   ```

   If your terminal cannot find `rolecrawl` afterwards, run `uv tool update-shell` and open a new one.
3. Install the program of your AI, and sign in:
   - **Claude:** install Claude Code as [its setup page](https://code.claude.com/docs/en/setup) says. Then run `claude` once, and sign in on the page it opens in your browser.
   - **ChatGPT:** install Codex and run `codex login` ([Codex](choosing-an-ai.md#codex)).
4. Install Git, which finds more companies to read, and a browser, which prints your applications as PDFs. On Fedora:

   ```sh
   sudo dnf install git chromium
   ```

   On Debian, `sudo apt install git chromium`. On Ubuntu, `sudo apt install git`, and [Google Chrome](https://www.google.com/chrome/) for the browser ([why](#a-browser-on-ubuntu)).
5. Install [Obsidian](https://obsidian.md) 1.14 or later, from its site. It shows the board. Without it, your matches are plain Markdown files in a folder.
6. Run the setup:

   ```sh
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

<a id="a-browser-on-ubuntu"></a>

### A browser on Ubuntu

Install Google Chrome there, not `chromium`. Ubuntu's `chromium` package [installs a snap](https://ubuntu.com/blog/chromium-in-ubuntu-deb-to-snap-transition), and a snap [has a `/tmp` of its own](https://snapcraft.io/docs/explanation/security/security-policies/). rolecrawl puts the page to print in `/tmp`, so a snap browser should not find it. This comes from those pages, not from a test on Ubuntu. If you have both, set `CHROME_PATH` to `/usr/bin/google-chrome` ([Finding the browser](troubleshooting.md#finding-the-browser)).

<a id="install-on-macos"></a>

## 🍎 Install on macOS

1. Install [Homebrew](https://brew.sh). Then install uv and Git, which finds more companies to read:

   ```sh
   brew install uv git
   ```

2. Install rolecrawl:

   ```sh
   uv tool install rolecrawl
   ```

   If your terminal cannot find `rolecrawl` afterwards, run `uv tool update-shell` and open a new one.
3. Install the program of your AI, and sign in. For ChatGPT, that is [Codex](choosing-an-ai.md#codex). For Claude, install Claude Code, then run `claude` once ([its setup page](https://code.claude.com/docs/en/setup)):

   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

4. Install a browser to print CVs and cover letters. Chrome is tried first; Chromium and Edge in `/Applications` work too:

   ```sh
   brew install --cask google-chrome
   ```

5. Install [Obsidian](https://obsidian.md) 1.14 or later, from its site. It shows the board. Without it, your matches are plain Markdown files in a folder.
6. Run the setup:

   ```sh
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board. The daily run is a LaunchAgent, which macOS lists under Login Items ([Schedule it on macOS](operations.md#schedule-it-on-macos)).

<a id="install-on-windows"></a>

## 🪟 Install on Windows

Run these in PowerShell.

1. Install uv, and Git, which finds more companies to read. Then close PowerShell and open it again, so both are found:

   ```powershell
   winget install --id=astral-sh.uv -e
   winget install Git.Git
   ```

2. Install rolecrawl:

   ```powershell
   uv tool install rolecrawl
   ```

   If PowerShell cannot find `rolecrawl` afterwards, run `uv tool update-shell` and open it again.
3. Install the program of your AI, and sign in. For ChatGPT, that is [Codex](choosing-an-ai.md#codex). For Claude, install Claude Code with its Windows installer, which gives `claude.exe`. Then run `claude` once ([its setup page](https://code.claude.com/docs/en/setup)):

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

   rolecrawl refuses the `claude.cmd` or `codex.cmd` of an npm install, because Windows would read its arguments by shell rules.
4. Install a browser to print CVs and cover letters. Chrome is tried first, then Chromium, then the Edge that comes with Windows:

   ```powershell
   winget install Google.Chrome
   ```

5. Install [Obsidian](https://obsidian.md) 1.14 or later, from its site. It shows the board. Without it, your matches are plain Markdown files in a folder.
6. Run the setup:

   ```powershell
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

What differs on Windows:

| | On Windows |
|---|---|
| Your files | Settings in `%APPDATA%\rolecrawl\`, everything else in `%LOCALAPPDATA%\rolecrawl\` ([Where your files live](reference.md#where-your-files-live)) |
| Daily runs | `rolecrawl schedule` registers a Task Scheduler task ([Schedule it on Windows](operations.md#schedule-it-on-windows)) |
| Alerts | No desktop alerts: set `notify_url` ([Alerts](alerts.md)) |
| The key file | Keep it in your own `%APPDATA%\rolecrawl\` folder, never a shared or synced one. Windows has no `chmod 600` ([The key file](reference.md#the-key-file)) |
| A CV that is a PDF | It is read with poppler, one of the extras below. Git for Windows brings a `pdftotext` of its own, which runs lines together, so rolecrawl does not use it for your CV |
| Changing the code | rolecrawl runs on Windows, but developing it there is not supported |

<a id="with-pipx"></a>

## 📦 With pipx

pipx uses a Python you already have, and rolecrawl needs 3.12 or later. Check with `python3 --version`, or `py --version` on Windows. Debian 12 and Ubuntu 22.04 install an older one, and the one that comes with macOS may be older too. [Use uv](#choose-a-way) there.

1. Install pipx with `sudo dnf install pipx`, `sudo apt install pipx` or `brew install pipx`. Then run `pipx ensurepath`.

   On Windows, install Python first, open PowerShell again, then install pipx ([its own steps](https://pipx.pypa.io/stable/how-to/install-pipx.html)):

   ```powershell
   winget install Python.Python.3.15
   py -m pip install --user pipx
   py -m pipx ensurepath
   ```

2. Open a new terminal, so `rolecrawl` is found.
3. Install rolecrawl:

   ```sh
   pipx install rolecrawl
   ```

The other steps are the ones for your system above.

<a id="from-a-clone"></a>

## 🌱 From a clone

A clone needs Python 3.12 or later, and Git. Any folder works, and this one is only an example:

```sh
git clone https://github.com/sgarciagallego/rolecrawl.git ~/Projects/rolecrawl
cd ~/Projects/rolecrawl
./rolecrawl init
```

Type each command as `./rolecrawl <command>`, in that folder. On Windows it is `python rolecrawl <command>`, and its messages name commands the same way. If `python` is not found there, or opens the Microsoft Store, type `py rolecrawl` instead.

To change the code, go on with [CONTRIBUTING.md](../CONTRIBUTING.md), on Linux or macOS.

<a id="optional-extras"></a>

## 🧩 Optional extras

rolecrawl works without these. `rolecrawl init` lists which ones it found.

| Extra | What it adds | How to get it |
|---|---|---|
| poppler | Setup can read a CV that is a PDF. The checks read your drafts' PDFs, so they can tell [what a program would read](application-rules.md#what-a-program-reads). Without it they read the HTML | `sudo dnf install poppler-utils`, `sudo apt install poppler-utils` or `brew install poppler`. On Windows, `scoop install poppler` or `conda install -c conda-forge poppler` |
| Desktop alerts | A notification after a run | On Linux, `libnotify` (`notify-send`). macOS has them built in. Windows has none: set `notify_url` ([Alerts](alerts.md)) |
| Node.js and the [technical-storyteller](https://github.com/sgarciagallego/agent-skills/tree/main/plugins/technical-storyteller) plugin, by rolecrawl's author | One more check on cover letters. Without them it is skipped | See `prose_check` in [Configuration](configuration.md#checks-on-your-cv-and-cover-letter) |

[Linux, macOS and Windows](reference.md#linux-macos-and-windows) lists everything that differs between the three. [Tested on](operations.md#tested-on) says what has been tried on each.

---

**Next:** [Daily use](daily-use.md) · [All guides](README.md)
