![The rolecrawl mark: a pointer dog with one paw raised](docs/images/logo.svg)

# rolecrawl

**Reads a thousand careers pages, then asks you.**

rolecrawl looks for software jobs that fit you, from your own computer. It reads the adverts on more than 1,300 company job boards, and drops the ones that break your rules. An AI then compares the rest with your experience.

The matches appear as cards on your board. Move a card into the **To draft** column, and rolecrawl writes a CV and a cover letter for that job. You read them and apply. rolecrawl never applies for you.

![A recording of the board. Jobs that fit arrive in Shortlisted, and one is dragged into the To draft column. It moves to Drafting by itself, and then to Ready to apply. Then its CV and its cover letter are shown. Each card shows how well the job fits the person's skills and values, where it is, what it pays, and its advert.](docs/images/board.gif)

*The board, with made-up jobs, in [Obsidian](https://obsidian.md), a free app for notes. The minutes that a draft takes are cut out. Here is [a still picture](docs/images/board.png).*

<a id="who-it-is-for"></a>

## 🎯 Who it is for

- **The work:** software jobs, remote, hybrid or on-site. The rules look for English words, so they can misjudge an advert in another language.
- **The place:** jobs open to people where you live. It knows these countries: Australia, Canada, France, Germany, India, Ireland, the Netherlands, New Zealand, Poland, Portugal, Singapore, Spain, Sweden, Switzerland, the UK and the US. For another, [add it](docs/customising.md#reference-lists) before the setup.
- **The computer:** rolecrawl runs on Linux, macOS and Windows. You type a few commands, then use the board.
- **The cost:** rolecrawl and Obsidian are free. [The AI is yours to choose](docs/choosing-an-ai.md):
  - a plan you already have, such as Claude Pro or ChatGPT Plus: usually nothing more
  - a key, paid by use: about $0.30 to $5 for a full day, and less on most days
  - a model on your own computer: nothing, and more mistakes
- **Your data:** your files stay on your computer. Your experience and the adverts go only to the AI you choose ([what is sent](docs/privacy.md)).

<a id="look-around-first"></a>

## 👀 Look around first

With uv ([step 1](#quick-start)), one command takes a made-up person through every step in a few seconds. It needs no setup, asks no AI and costs nothing:

```sh
uvx rolecrawl demo
```

[The tutorial](docs/tutorial.md) shows you round what it leaves.

<a id="prerequisites"></a>
<a id="what-you-need"></a>

## 📦 What you need

- **An AI.** Claude is the one checked on our test adverts. Claude Code comes with a paid Claude plan, [from about $20 a month](https://claude.com/pricing).
- **[Obsidian](https://obsidian.md) 1.14 or later,** to see the board.
- **Your CV,** best as a Word or OpenDocument file.
- **Chrome, Chromium or Edge,** to print applications as PDFs. This can wait.
- **Git,** optional: it finds more companies to read.

[Installing rolecrawl](docs/install.md) has every step for your system.

<a id="quick-start"></a>

## 🚀 Quick start

These steps end with your first matches on the board. They take about half an hour.

1. **Install uv,** which brings the Python that rolecrawl needs:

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

   If your terminal cannot find `rolecrawl` afterwards, run `uv tool update-shell` and open a new one.

3. **Get your AI ready.** For Claude, [install Claude Code](https://code.claude.com/docs/en/setup), run `claude` once and sign in. For another, follow [its section](docs/choosing-an-ai.md#the-ais-one-by-one).

4. **Set it up:**

   ```sh
   rolecrawl init
   ```

   It asks six or seven questions, starting with your CV. Enter takes the answer in brackets, and you can stop and go on later. Then it offers to look for jobs. That takes several minutes and downloads about 350 MB. The AI rates ten adverts, and the good ones go on the board.

5. **Open the board.** In Obsidian, choose **Open folder as vault** and pick `Notes` in your home folder, or the folder you named. Then open `Tracker` in `Job search`. For colour, turn on `job-tracker` in Settings, Appearance, CSS snippets.

6. **Read `Evidence.md`,** in `Career` in your home folder. Setup wrote it from your CV, and every rating and letter rests on it. Add what is missing, and list what you have never used under "Known gaps".

`rolecrawl status` says at any time what needs you. [Fixing problems](docs/troubleshooting.md) has more.

<a id="draft-your-first-application"></a>

## 📝 Draft your first application

1. **Fill in `Master CV.html`,** beside `Evidence.md`, with all you might put on a CV. `rolecrawl preview` shows how it looks, and [the look is yours to change](docs/your-cv.md).
2. **Start the daily run,** which also watches the board:

   ```sh
   rolecrawl schedule
   ```

3. **Move a card into the To draft column,** by dragging it or [from the keyboard](docs/applications.md#move-a-card-without-dragging). The AI reads up on the company, writes both documents and checks them against your experience. That usually takes 5 to 15 minutes. Then the card is in **Ready to apply**.
4. **Read both documents.** The role's `Application` note links them, and [says what to check](docs/applications.md#drafting). Then apply on the company's own site.

<a id="learn-more"></a>

## 📚 Learn more

| To | Read |
|---|---|
| Work through your matches | <a id="daily-use"></a><a id="the-run-note"></a>[Daily use](docs/daily-use.md) |
| Fix something that went wrong | [Fixing problems](docs/troubleshooting.md) |
| Change what it looks for | [Configuration](docs/configuration.md) and [Customising](docs/customising.md) |
| Edit and send an application | [Drafting and checking](docs/applications.md), and [its rules](docs/application-rules.md) |
| Upgrade, back up or uninstall | [Running it](docs/operations.md) |
| Run it on a server | [Server](docs/deployment.md), [vault sync](docs/vault-sync.md) and [alerts](docs/alerts.md) |
| Keep it private and safe | <a id="using-it-securely"></a>[What stays and what is sent](docs/privacy.md) |
| Know where adverts come from | <a id="data-sources-and-terms"></a>[Data sources and terms](docs/data-sources.md) |
| Understand it | <a id="how-it-works"></a>[How it works](docs/how-it-works.md) |
| Look up a command or a file | [Reference](docs/reference.md) |
| Change the code | <a id="development"></a>[Contributing](CONTRIBUTING.md). Developing rolecrawl itself needs Linux or macOS |

<a id="getting-help"></a>

## 🛟 Getting help

- **A bug, or a job judged wrongly:** open an [issue](https://github.com/sgarciagallego/rolecrawl/issues). Leave out your settings and anything personal.
- **A security problem:** report it privately, as [SECURITY.md](SECURITY.md) says.
- **rolecrawl read your website:** see [how to turn it away](docs/data-sources.md#if-you-run-a-site).

[Sergio Garcia Gallego](https://github.com/sgarciagallego) maintains rolecrawl in spare time, so an answer can take a few days.

<a id="disclaimer"></a>

## ⚖️ Disclaimer

The AI can be wrong. Read every review, CV and letter before you rely on it: what you send is your own statement. Role notes can name other people, so keep them private. There is no warranty.

<a id="licence"></a>

## 📄 Licence

The code is under the [MIT licence](LICENCE). Its two fonts, Public Sans and Newsreader, are under the SIL Open Font License. The lists it ships [keep their own](docs/data-sources.md#licences).
