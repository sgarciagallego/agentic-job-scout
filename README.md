<h1 align="center"><a id="rolecrawl"></a><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/wordmark-dark.svg"><img src="docs/images/wordmark-light.svg" alt="rolecrawl" width="320"></picture></h1>

<p align="center"><strong>Job hunting made simple</strong></p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/README.md">Guides</a> ·
  <a href="docs/privacy.md">Privacy</a> ·
  <a href="#getting-help">Getting help</a>
</p>

<p align="center"><img src="docs/images/board.gif" alt="A recording of the board. Jobs that fit arrive in Shortlisted, and one is dragged into the To draft column. It moves to Drafting by itself, and then to Ready to apply. Then its CV and its cover letter are shown. Each card shows how well the job fits the person's skills and values, where it is, what it pays, and its advert." width="100%"></p>

<p align="center"><em>The board, with made-up jobs, in <a href="https://obsidian.md">Obsidian</a>, a free app for notes.<br>The minutes that a draft takes are cut out. Here is <a href="docs/images/board.png">a still picture</a>.</em></p>

<p align="center">
  rolecrawl looks for software jobs that fit you, from your own computer.<br>
  You choose one, and it writes a CV and cover letter for you to send.
</p>

<p align="center"><strong><a href="#look-around-first">Try it on made-up jobs</a></strong> &nbsp;·&nbsp; <strong><a href="#quick-start">Set it up</a></strong></p>

<a id="look-around-first"></a>

## 👀 Look around first

With uv ([step 1](#quick-start)), this takes a made-up person through every step in seconds. It needs no setup and no AI:

```sh
uvx rolecrawl demo
```

[The tutorial](docs/tutorial.md) shows you round it, in [Obsidian](https://obsidian.md).

<a id="what-it-does-for-you"></a>

## 🔎 What it does for you

- **Too many adverts to read?** It reads over 1,200 company job boards, and drops the jobs that break your rules.
- **Which ones suit you?** An AI compares the rest with your experience, and the matches become cards on your board.
- **Another CV and letter to write?** Move a card into **To draft**, and rolecrawl writes both.
- **Is it true to you?** Both are checked against your experience.

<a id="what-it-will-not-do"></a>
<a id="disclaimer"></a>

## ✋ What it will not do

- **Apply for you.** You send every application yourself.
- **Be right every time.** Read every CV and letter before you send it, as it is your own statement.
- **Read LinkedIn, Indeed or Glassdoor.** Their terms ban bots. You can [give it an advert from there](docs/add-an-advert.md#from-the-command-line) yourself.

<a id="what-leaves-your-computer"></a>
<a id="using-it-securely"></a>

## 📤 What leaves your computer

Your files stay on it, and rolecrawl collects nothing about how you use it. It sends:

- **To the AI you choose:** the adverts and your experience, and for a draft your CV and name. A model on your own computer keeps them there.
- **To the sites it reads:** its name, and sometimes your search words and country.
- **To addresses you set:** your alerts.

[What stays and what is sent](docs/privacy.md) has every case.

<a id="how-it-works"></a>

## 🏗️ How it works

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.svg"><img src="docs/images/how-it-works-light.svg" alt="Six steps in two rows. Every day, by itself: rolecrawl reads adverts, your rules filter them, and the AI rates the rest. When you decide: you choose a card, the AI drafts a CV and a letter, and you apply." width="540"></picture></p>

[How it works](docs/how-it-works.md) explains each step.

<a id="who-it-is-for"></a>

## 🎯 Who it is for

- **The work:** software jobs, remote, hybrid or on-site. Other work is possible, [with more to set up](docs/what-it-looks-for.md#work-outside-software). The rules look for English words.
- **The place:** jobs open to people where you live. It knows these countries: Australia, Canada, France, Germany, India, Ireland, the Netherlands, New Zealand, Poland, Portugal, Singapore, Spain, Sweden, Switzerland, the UK and the US. For another, [add it](docs/customising.md#reference-lists) before the setup.
- **The computer:** rolecrawl runs on Linux, macOS and Windows. No person has [tried the last two](docs/known-limits.md#tested-on) yet.
- **The cost:** rolecrawl and Obsidian are free. [The AI is yours to choose](docs/choosing-an-ai.md):
  - a plan you have, such as Claude Pro or ChatGPT Plus: usually nothing more
  - a key, which its maker bills by use: about $0.30 to $5 for a full day
  - a model on your own computer: nothing, and more mistakes

<a id="prerequisites"></a>
<a id="what-you-need"></a>

## 📦 What you need

- **An AI.** Claude is the one checked on our test adverts, with a plan [from about $20 a month](https://claude.com/pricing).
- **Obsidian 1.14 or later.**
- **Your CV,** best as a Word or OpenDocument file.
- **Chrome, Chromium or Edge,** before your first preview or draft.
- **Git,** optional, to find more companies.

<a id="quick-start"></a>

## 🚀 Quick start

It takes about half an hour, in a terminal. If you have never used one, follow [Installing rolecrawl](docs/install.md), which leaves nothing out.

1. **Install uv,** which brings the Python that rolecrawl needs. Then open a new terminal:

   | System | Command |
   |---|---|
   | macOS, with [Homebrew](https://brew.sh) | `brew install uv` |
   | Windows | `winget install --id=astral-sh.uv -e` |
   | Fedora | `sudo dnf install uv` |
   | Another Linux | [uv's installer](https://docs.astral.sh/uv/getting-started/installation/) |

2. **Install rolecrawl:**

   ```sh
   uv tool install rolecrawl
   ```

   If your terminal cannot find it afterwards, run `uv tool update-shell` and open a new one.

3. **Get your AI ready.** For Claude, [install Claude Code](https://code.claude.com/docs/en/setup), run `claude` once, sign in, and type `/exit`. For another, follow [its section](docs/ais.md).

4. **Set it up:**

   ```sh
   rolecrawl init
   ```

   For your CV, drag the file onto the window. Then it asks where you live, how you want to work and [a few more things](docs/install.md#what-setup-asks).

5. **Check your evidence,** while setup waits at "Look for jobs now?". It is `Evidence.md`, in `Career` in your home folder. The AI rates every advert against it, so [add what your CV leaves out](docs/evidence-and-master-cv.md).

   Then answer yes. The search takes several minutes and downloads about 350 MB. The AI rates ten adverts, and the good ones go on the board.

6. **Open the board.** Install [Obsidian](https://obsidian.md), choose **Open folder as vault**, and pick `Notes` in your home folder, or the folder you named. Then open `Tracker` in `Job search`, and scroll right to **Shortlisted**. For colour, turn on `job-tracker` in Settings, Appearance, CSS snippets.

`rolecrawl status` says what needs you, and `rolecrawl doctor` what does not work. [Fixing problems](docs/troubleshooting.md) has more.

<a id="draft-your-first-application"></a>

## 📝 Draft your first application

1. **Fill in `Master CV.html`,** beside `Evidence.md`, with all you might put on a CV. [Each step is here](docs/evidence-and-master-cv.md#your-master-cv), and `rolecrawl preview` shows the result.
2. **Start the daily run,** which also watches the board. On macOS and Windows, it can start a run at once:

   ```sh
   rolecrawl schedule
   ```

3. **Move a card into To draft,** by dragging it or [from the keyboard](docs/daily-use.md#move-a-card-without-dragging). The AI writes both documents, usually in 5 to 15 minutes. The card is then in **Ready to apply**.
4. **Read both documents,** which the role's `Application` note links. [Change what you would never say](docs/applications.md#change-it), then send them on the company's own site.

<a id="learn-more"></a>

## 📚 Learn more

| To | Read |
|---|---|
| Work through your matches | <a id="daily-use"></a><a id="the-run-note"></a>[Daily use](docs/daily-use.md) |
| Find a file of yours | [Your files](docs/your-files.md) |
| Change what it looks for | [What it looks for](docs/what-it-looks-for.md) |
| Upgrade, back up or uninstall | [Running it](docs/operations.md) |
| See what it cannot do | [Known limits](docs/known-limits.md) |
| Find any page | [All the guides](docs/README.md) |
| Change the code | <a id="development"></a>[Contributing](CONTRIBUTING.md). Developing rolecrawl itself needs Linux or macOS |

<a id="getting-help"></a>

## 🛟 Getting help

- **A bug, or a job judged wrongly:** open an [issue](https://github.com/sgarciagallego/rolecrawl/issues). Leave out your settings and anything personal.
- **A security problem:** [report it privately](SECURITY.md).
- **rolecrawl read your website:** see [how to turn it away](docs/data-sources.md#if-you-run-a-site).

[Sergio Garcia Gallego](https://github.com/sgarciagallego) maintains rolecrawl in spare time. An answer can take days.

<a id="credits"></a>
<a id="data-sources-and-terms"></a>

## 🙏 Credits

rolecrawl finds new companies for you in the [career-ops employer registry](https://github.com/career-ops-hq/career-ops/tree/main/employers), kept by its contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Most of the list it starts with comes from [`ats-company-slugs`](https://github.com/datakit457/ats-company-slugs) and [`ats-career-boards`](https://github.com/7bshiup/ats-career-boards). [Data sources](docs/data-sources.md#credits) has every credit and licence.

<a id="licence"></a>

## 📄 Licence

The code is under the [MIT licence](LICENCE), with no warranty. The fonts and lists it ships [have their own](docs/data-sources.md#licences).
