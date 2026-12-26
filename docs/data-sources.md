<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 5 minutes to read

# Data sources and terms

Where rolecrawl's adverts and lists come from, how it treats each site it reads, and whom it credits.

<a id="if-you-run-a-site"></a>

## 🚪 If you run a site

People run rolecrawl on their own computers, for their own job search. So its requests come from many addresses, and each names itself: `rolecrawl/<version>`, with a link to the project.

To turn it away, add this to your robots.txt, which it reads again once a day:

```
User-agent: rolecrawl
Disallow: /
```

To slow it down, give it a `Crawl-delay`, which it keeps up to 10 seconds. If something it does troubles your site, [open an issue](https://github.com/sgarciagallego/rolecrawl/issues).

<a id="what-it-reads"></a>

## 📥 What it reads

It reads public APIs, public feeds, and careers pages that allow it:

- **Company job boards,** over 1,200 to start with.
- **Job feeds:** Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable's search.
- **An advert you add,** from the one link you give, by the same rules. With `--text`, nothing is fetched.

**It cannot read SmartRecruiters for now,** as its robots.txt turns every automated reader away. On Pinpoint each company decides, and about half let readers in. Breezy and Workday refuse some networks, and the run note names what it could not read.

**It never reads LinkedIn, Indeed, Glassdoor or Levels.fyi,** as their terms ban bots. Nor may the AI that looks up companies. You can still add a job from there by pasting its text.

### How often, and by which address

A run reads the feeds at most every six hours, which is within what each allows. `./rolecrawl collect` leaves them out, and so saves a reading for the run.

Workday, HiBob and Workable's search are read through the addresses that their own careers pages use. None of the three publishes those for others, so they can change or stop without notice.

<a id="how-it-reads-a-site"></a>

## 🤝 How it reads a site

- **It follows robots.txt** ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309)), also where a redirect leads.
- **It spaces its requests out,** more where a site asks. Lever and Workday get one a second.
- **It waits when told to.** After "too many requests", the program that asked leaves that address until its time is over, a day at most.
- **It gives up politely.** After a second such answer, or a wait of over a minute, all its programs leave the site alone.
- **It reads public addresses only.** No link or redirect can lead it to a private one, such as your router's.
- **It stops at a limit.** An answer over 50 MB, or one that takes over two minutes, counts as none.

You can change the pauses in [your own copy](customising.md#what-you-can-change) of `data/hosts.toml`. A proxy in `http_proxy` or `https_proxy` is not used for these reads.

### When a site is busy

A company job board that could not be read gets a second try in the same run. After a refusal, that is at least five minutes later, at a quarter of the pace.

A job site that gives each company its own address counts as one site, with one pace. When three companies there refuse in a row, the rest are left alone.

A robots.txt read in the last 30 days still holds while the site cannot give a new one. With none, the run leaves the site alone.

### The terms

The robots.txt of Remotive and Himalayas covers an API that each publishes for others to use. So those two paths are read under [Remotive's API terms](https://github.com/remotive-com/remote-jobs-api) and [Himalayas' API terms](https://himalayas.app/api).

rolecrawl is built to stay within the terms that its sources publish. If a source changes its terms, they win. It is you who runs it, so keeping to them is up to you.

<a id="credits"></a>

## 🙏 Credits

### Adverts

A role found on a job feed keeps the feed's link in its notes, beside the employer's own advert. Himalayas, Remotive, RemoteOK, Jobicy and [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) ask for that. For Himalayas, that link is also the one you apply with, as its terms ask.

### Pay

Estimates for the UK come from [ITJobsWatch](https://www.itjobswatch.co.uk), CC BY-NC-SA, and each one names it. It is asked only when you live in the UK and are paid in pounds, and at most once every 30 days.

### Names of tools

The claim check knows tools by `data/tools.toml`. Its names come from two sources, and the file gives the full credit:

- The [O*NET 31.1 Database](https://www.onetcenter.org/database.html), CC BY 4.0. Some of its names are shortened.
- The [Stack Overflow Developer Survey](https://survey.stackoverflow.co/2025/technology).

### Lists of companies

Only the addresses of job boards are taken from these. In `companies.json`, each job board's `from` says which one it came from:

- The [career-ops](https://github.com/career-ops-hq/career-ops/tree/main/employers) employer registry, CC BY 4.0.
- [datakit457/ats-company-slugs](https://github.com/datakit457/ats-company-slugs), CC0.
- [`Company career boards by ATS (ats-career-boards)`](https://github.com/7bshiup/ats-career-boards), CC BY 4.0. Its makers also run the [career-site-jobs Apify actor](https://apify.com/improved_gravity_qb7/greenhouse-lever-ashby-personio-jobs-scraper).
- "source not recorded", for some that came with rolecrawl, as the project does not know where they are from.

The career-ops registry credits three lists in turn. Two are under CC BY 4.0: ATS Company Directory by LastRound AI, and ATS Career Page URLs by Latmay. The third, kalil0321/ats-scrapers, is under MIT.

<a id="licences"></a>

## 📄 Licences

| Part | Licence |
|---|---|
| rolecrawl's code | [MIT](../LICENCE) |
| The lists in `data/` that come from others | Their own, given under [Credits](#credits) |
| Public Sans and Newsreader, the two fonts it comes with | [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/) |
| Other software in the container images | Their own ([Licences in the image](development/container.md#licences-in-the-image)) |
| Claude Code, in the image whose tag ends in `-claude-code` | Anthropic's [own terms](https://code.claude.com/docs/en/legal-and-compliance) |

---

[All guides](README.md)
