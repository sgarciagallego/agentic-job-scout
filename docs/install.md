<!-- Diátaxis: how-to -->
[Guides](README.md) › [Get started](README.md#get-started) · 7 minutes to read

# Installing rolecrawl

Every step on Linux, macOS and Windows, from nothing to the first question of the setup. Go to your system, and follow its steps in order.

<a id="choose-a-way"></a>

## 🧭 Choose a way

The steps here use uv, which suits most people.

| Way | Choose it when | It needs |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | You want the simplest one | Nothing first, as it brings its own Python |
| [pipx](#with-pipx) | You use pipx already | Python 3.12 or later |
| [A clone](#from-a-clone) | You want to read or change the code | Python 3.12 or later, and Git |
| [A container](deployment.md) | It will run on a server | Docker or Podman |

With uv or pipx, the command is `rolecrawl`. Some guides are written for a clone and say `./rolecrawl`: type `rolecrawl` there.

You also need an AI assistant. The steps show the two that work on a plan, Claude and ChatGPT. For [any other](choosing-an-ai.md), leave step 3 out: setup asks which AI you use, and for its key.

Claude with a key needs [one more package](ais.md#use-claude-with-a-key). Obsidian shows the board, and without it your matches are plain text files in a folder.

<a id="install-on-linux"></a>

## 🐧 Install on Linux

1. Install uv. On Fedora:

   ```sh
   sudo dnf install uv
   ```

   Elsewhere, use [uv's own installer](https://docs.astral.sh/uv/getting-started/installation/), and open a new terminal.
2. Install rolecrawl:

   ```sh
   uv tool install rolecrawl
   ```

3. Install the program of your AI, and sign in: [Claude Code](https://code.claude.com/docs/en/setup), then run `claude` once, or [Codex](ais.md#install-codex-and-sign-in).
4. Install Git, which finds more companies to read, and a browser, which prints your CV and letters. On Fedora or Debian:

   ```sh
   sudo dnf install git chromium
   sudo apt install git chromium
   ```

   On Ubuntu, install Git alone, and take [Google Chrome](#a-browser-on-ubuntu) as the browser.
5. Install [Obsidian](https://obsidian.md) 1.14 or later, which shows the board.
6. Run the setup:

   ```sh
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

<a id="a-browser-on-ubuntu"></a>

### A browser on Ubuntu

Take [Google Chrome](https://www.google.com/chrome/) there, not `chromium`. Ubuntu's `chromium` [is a snap](https://ubuntu.com/blog/chromium-in-ubuntu-deb-to-snap-transition), and a snap [has a `/tmp` of its own](https://snapcraft.io/docs/explanation/security/security-policies/). The page to print is in `/tmp`, so a snap should not find it, though nobody has tried it here.

If you have both, [show rolecrawl which one to use](#show-it-another-browser): `/usr/bin/google-chrome`.

<a id="install-on-macos"></a>

## 🍎 Install on macOS

1. Install [Homebrew](https://brew.sh). Then install uv, and Git, which finds more companies to read:

   ```sh
   brew install uv git
   ```

2. Install rolecrawl:

   ```sh
   uv tool install rolecrawl
   ```

3. Install the program of your AI, and sign in. For ChatGPT, that is [Codex](ais.md#install-codex-and-sign-in). For Claude:

   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   claude
   ```

4. Install a browser, which prints your CV and letters. Skip this if you have Chrome, Chromium or Edge in `/Applications`:

   ```sh
   brew install --cask google-chrome
   ```

5. Install [Obsidian](https://obsidian.md) 1.14 or later, which shows the board.
6. Run the setup:

   ```sh
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

<a id="install-on-windows"></a>

## 🪟 Install on Windows

Run these in PowerShell.

1. Install uv, and Git, which finds more companies to read. Then close PowerShell and open it again:

   ```powershell
   winget install --id=astral-sh.uv -e
   winget install Git.Git
   ```

2. Install rolecrawl:

   ```powershell
   uv tool install rolecrawl
   ```

3. Install the program of your AI, and sign in. For ChatGPT, that is [Codex](ais.md#install-codex-and-sign-in). For Claude:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   claude
   ```

   Use these installers, not npm: rolecrawl refuses the `claude.cmd` or `codex.cmd` that npm gives.
4. Install Chrome, which prints your CV and letters. The Edge that comes with Windows works too, so you can skip this:

   ```powershell
   winget install Google.Chrome
   ```

5. Install [Obsidian](https://obsidian.md) 1.14 or later, which shows the board.
6. Run the setup:

   ```powershell
   rolecrawl init
   ```

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

### What differs on Windows

- **Your settings and keys** are in `%APPDATA%\rolecrawl\`. Never share or sync that folder. The rest is in `%LOCALAPPDATA%\rolecrawl\`.
- **There are no desktop alerts.** To be told of new roles, [set `notify_url`](alerts.md).
- **To read a CV that is a PDF,** setup needs [poppler](#optional-extras). The `pdftotext` that comes with Git runs lines together, so it is not used.
- **You cannot develop rolecrawl there,** only use it.

[Linux, macOS and Windows](files.md#linux-macos-and-windows) lists every difference, and [Tested on](files.md#tested-on) says what was tried on each.

<a id="your-terminal-cannot-find-rolecrawl"></a>

## 🔧 Your terminal cannot find rolecrawl

Run this, and open a new terminal:

```sh
uv tool update-shell
```

With pipx, it is `pipx ensurepath`.

<a id="with-pipx"></a>

## 📦 With pipx

1. Check that `python3 --version` says 3.12 or later, or `py --version` on Windows. Debian 12, Ubuntu 22.04 and some Macs have an older one: [use uv](#choose-a-way).
2. Install pipx with `sudo dnf install pipx`, `sudo apt install pipx` or `brew install pipx`. On Windows, [install Python first](https://pipx.pypa.io/stable/how-to/install-pipx.html):

   ```powershell
   winget install Python.Python.3.15
   ```

   Then open PowerShell again, and run:

   ```powershell
   py -m pip install --user pipx
   py -m pipx ensurepath
   ```

3. On Linux and macOS, run `pipx ensurepath`. On every system, open a new terminal.
4. Install rolecrawl:

   ```sh
   pipx install rolecrawl
   ```

The other steps are those of your system.

<a id="from-a-clone"></a>

## 🌱 From a clone

This stands in for uv and `uv tool install`. Take the other steps for your system first, up to the setup. Any folder will do:

```sh
git clone https://github.com/sgarciagallego/rolecrawl.git ~/Projects/rolecrawl
cd ~/Projects/rolecrawl
./rolecrawl init
```

Type each command in that folder, as `./rolecrawl <command>`. On Windows it is `python rolecrawl <command>`, or `py rolecrawl` when `python` is not found or opens the Microsoft Store.

Then go on from [step 5 of the quick start](../README.md#quick-start), where you open the board.

To change the code, go on with [CONTRIBUTING.md](../CONTRIBUTING.md).

<a id="optional-extras"></a>

## 🧩 Optional extras

rolecrawl works without these, and `rolecrawl doctor` says which of them you lack.

| Extra | What it adds |
|---|---|
| poppler | Setup can read a CV that is a PDF, and the checks can read [your drafts as a program would](checks.md#what-a-program-reads) |
| `notify-send`, on Linux | A notification after a run. macOS has this built in |
| [Node.js and a plugin](configuration.md#checks-on-your-cv-and-cover-letter) | One more check on the wording of your letters |

To install poppler, use the line for your system:

```sh
sudo dnf install poppler-utils            # Fedora
sudo apt install poppler-utils            # Debian and Ubuntu
brew install poppler                      # macOS
scoop install poppler                     # Windows, with Scoop
conda install -c conda-forge poppler      # Windows, with conda
```

<a id="finding-the-browser"></a>

## 🔍 Finding the browser

rolecrawl prints with the first browser it finds. It tries `CHROME_PATH`, then these:

| System | Where it looks, in order |
|---|---|
| Linux | `chromium`, `chromium-browser`, `google-chrome`, `google-chrome-stable` and `chrome` on your `PATH` |
| macOS | The same, then Chrome, Chromium and Edge in `/Applications` |
| Windows | Chrome, Chromium and Edge, where their installers put them |

Last comes [Playwright](https://playwright.dev)'s Chromium, if you have it, in Playwright's own cache or in `PLAYWRIGHT_BROWSERS_PATH`.

<a id="show-it-another-browser"></a>
<a id="using-a-browser-it-cannot-find"></a>

### Show it another browser

1. Put the full path of the browser's program in `CHROME_PATH`. On Linux and macOS, add this to `~/.bashrc` or `~/.zshrc`:

   ```sh
   export CHROME_PATH="/opt/google/chrome/chrome"
   ```

   On Windows, use PowerShell:

   ```powershell
   setx CHROME_PATH "C:\Apps\Chrome\chrome.exe"
   ```

2. Open a new terminal, and run `rolecrawl doctor`. It says whether that browser makes a PDF.
3. On Linux, tell the scheduled runs too. Run `systemctl --user edit rolecrawl-watch.service`, and add these lines:

   ```ini
   [Service]
   Environment=CHROME_PATH=/opt/google/chrome/chrome
   ```

   Do the same for `rolecrawl.service`. Then run `systemctl --user restart rolecrawl-watch.service`.

On macOS, the watcher never sees `CHROME_PATH`, so put the browser in `/Applications`. On Windows, nobody has yet tried whether the scheduled task sees it. The key file `env` does not take it on any system.

---

[All guides](README.md)
