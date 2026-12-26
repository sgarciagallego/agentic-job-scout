<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 3 minutes to read

# Known limits

What rolecrawl cannot do, what it does less well, and what nobody has tried yet. If you meet a limit that is not here, please [tell us](https://github.com/sgarciagallego/rolecrawl/issues).

<a id="when-something-else-suits-you-better"></a>

## 🧭 When something else suits you better

- **You want applications sent for you.** rolecrawl never applies. It writes, and you send.
- **You look mainly on LinkedIn, Indeed or Glassdoor.** Their terms ban programs, so you [give it each advert](add-an-advert.md#when-the-page-cannot-be-read) from there yourself.
- **You want an app with buttons for everything.** You move cards in Obsidian, and the rest is commands and text files.
- **You work outside software.** Setup takes any job titles and any field. But rolecrawl was made for software jobs, and is tested on those.

<a id="jobs-it-can-miss"></a>
<a id="jobs-it-can-miss-or-misjudge"></a>

## 🔎 Jobs it can miss or misjudge

| Limit | What you can do |
|---|---|
| It reads job boards that it knows, and not every careers page | [Add a company](what-it-looks-for.md#a-company-or-a-careers-page), or an advert |
| Its rules look for English words, and can misjudge other languages | Look at "Kept out by your rules" in [the run note](daily-use.md#the-run-note) |
| It knows only the countries that the [README](../README.md#who-it-is-for) lists | [Add yours](customising.md#add-a-country) |
| The ratings were tested on adverts for web jobs | [Compare them with your own decisions](look-back.md#calibration) |
| An AI makes mistakes, in a rating and in a letter | Read each one before you rely on it |

### Sites that turn rolecrawl away

- **SmartRecruiters** turns every automated reader away, so all of its adverts are skipped.
- **Pinpoint** leaves it to each company, and about half let readers in.
- **Breezy and Workday** refuse some networks. The run note names what it could not read.

rolecrawl does as each site asks, and never works round it. [Data sources](data-sources.md) has the rules of each one.

<a id="tested-on"></a>
<a id="what-nobody-has-tried"></a>

## 🧪 What nobody has tried

| System | Tested on every change | Tried by a person |
|---|---|---|
| Linux | Yes | Yes |
| macOS | Yes, when GitHub has a Mac free | Not yet |
| Windows | Yes | Not yet |

On macOS and Windows, that covers the schedule, the watcher and the alerts too. If you use either, please [say what works and what fails](https://github.com/sgarciagallego/rolecrawl/issues). [What the tests prove](development/releases-and-ci.md#tested-on-macos-and-windows) has the details.

### Smaller things

- **Most of the AIs.** Claude is the one tested on our adverts, and [each other one](ais.md) says under "Checked" how far it was tried.
- **Obsidian on a phone.** You can read and move cards there, and nobody has added an advert with it.
- **Ubuntu's `chromium`.** It is a snap, which has a `/tmp` of its own, so it may not find the page to print. Use Google Chrome.
- **`CHROME_PATH` in a scheduled run on Windows.** Install Chrome where its installer puts it, and you do not need it.
- **The mark on alerts,** outside KDE Plasma. The alert itself does not depend on it.

Windows shows no alerts of its own. To be told of new jobs there, [set up your phone](alerts.md#on-your-phone).

<a id="on-a-server"></a>

## 📡 On a server

- **It has no web page.** You see the board in Obsidian, with your vault [synced](vault-sync.md).
- **LiveSync's own way out of a conflict** is untested here. [The guide](livesync.md) says where it comes in.

---

[All guides](README.md)
