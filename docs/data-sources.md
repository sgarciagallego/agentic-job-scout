<!-- Diátaxis: reference -->
[Guides](README.md) › [Look it up](README.md#look-it-up) · 5 minutes to read

# Data sources and terms

This page says where rolecrawl's adverts and lists come from, how it treats each site it reads, and whom it credits. For how a run uses them, see [How the pipeline works](how-it-works.md).

<a id="if-you-run-a-site"></a>

## 🚪 If you run a site

rolecrawl is a tool that people run on their own computers, for their own job search. So requests come from many addresses, and each names itself: `rolecrawl/<version>`, with a link to the project.

To turn it away, add this to your robots.txt. It reads your robots.txt again once a day:

```
User-agent: rolecrawl
Disallow: /
```

To slow it down, give it a `Crawl-delay`, which it keeps up to 10 seconds. If something it does troubles your site, [open an issue](https://github.com/sgarciagallego/rolecrawl/issues).

<a id="what-it-reads"></a>

## 📥 What it reads

It reads public APIs, public feeds, and careers pages that allow it.

| Source | What to know |
|---|---|
| Company job boards | Over 1,300 to start, on the platforms that [Collect](how-it-works.md#1-collect) lists. SmartRecruiters' and Pinpoint's robots.txt turn every automated reader away, so their job boards are skipped |
| Job feeds | Himalayas, Jobicy, Remotive, We Work Remotely, RemoteOK, Arbeitnow, Hacker News "Who is hiring" and Workable's search. Runs read them at most every six hours, inside what each publishes. Remotive allows four calls a day. `./rolecrawl collect` does not read them, so that each reading is kept for a run |
| Unofficial addresses | Workday and HiBob job boards and Workable's search are read through the addresses their own careers pages use. None of the three publishes them as an API, so they can change or stop without notice |
| An advert you add by hand | `./rolecrawl add` reads the one link you give, by the same rules. On a job board it knows, it reads that job board as a run does. Anywhere else, it reads the page itself. With `--text`, it fetches nothing |

LinkedIn, Indeed, Glassdoor and Levels.fyi are never read, because their terms ban bots. Company research is blocked from fetching them too, whichever AI does it. For an advert there, give its text with `--text` instead.

<a id="how-it-reads-a-site"></a>

## 🤝 How it reads a site

- **It follows robots.txt** ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309)), also where a redirect leads. A site whose robots.txt cannot be asked for is left alone for that run.
- **It spaces its requests out,** more where a site asks. Lever gets one a second.
- **It waits when told to.** A site that answers "too many requests" is given the time it asks for, once, by every request to it. The same goes for its robots.txt, and nothing on the site is read until that has answered.
- **It gives up politely.** A site that answers so again is left alone for the rest of the run. So is one that asks for over a minute, or names no time.
- **It reads public addresses only,** over `http` or `https`. A link or a redirect cannot reach a private or local address, such as your router's. A proxy set in `http_proxy` or `https_proxy` is not used for these reads.
- **It stops at a limit.** An answer over 50 MB, or one that takes over two minutes, is cut off and treated as no answer.

The pauses are in `data/hosts.toml`, which you can [copy and change](customising.md#what-you-can-change). The robots.txt of Remotive and of Himalayas covers an API that each publishes for others to use. So those two paths are read under [Remotive's API terms](https://github.com/remotive-com/remote-jobs-api) and [Himalayas' API terms](https://himalayas.app/api).

rolecrawl is built to stay within the terms that its sources publish. As you run it, keeping to them is up to you. If a source changes its terms, they win.

<a id="credits"></a>

## 🙏 Credits

- **Adverts:** one found on a job feed keeps the feed's link in its notes (`found_on`), beside the employer's own advert. Himalayas, Remotive, RemoteOK, Jobicy and [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) ask for that. An advert from Himalayas keeps its Himalayas link as the one to apply with, as the terms ask. The employer's own page is a second link.
- **Pay:** [ITJobsWatch](https://www.itjobswatch.co.uk), CC BY-NC-SA. It is fetched at most once every 30 days and credited in each estimate. It is used only when you live in the UK and your pay is in pounds.
- **Tool names:** `data/tools.toml`, the list the claim check uses, has names from two sources. The [O*NET 31.1 Database](https://www.onetcenter.org/database.html) is under CC BY 4.0, and some of its names are shortened. The file gives the full credit. Others come from the [Stack Overflow Developer Survey](https://survey.stackoverflow.co/2025/technology).
- **Company lists:** these are the shipped `data/companies.json`, and the job boards that discovery adds to your own `companies.json`. Only job board addresses are used. Each job board's `from` field names its source, one of these:
  - The [career-ops](https://github.com/career-ops-hq/career-ops/tree/main/employers) employer registry, CC BY 4.0. It credits ATS Company Directory by LastRound AI and ATS Career Page URLs by Latmay, both CC BY 4.0, and kalil0321/ats-scrapers, MIT.
  - [datakit457/ats-company-slugs](https://github.com/datakit457/ats-company-slugs), CC0.
  - [`Company career boards by ATS (ats-career-boards)`](https://github.com/7bshiup/ats-career-boards), CC BY 4.0. Its makers also run the [career-site-jobs Apify actor](https://apify.com/improved_gravity_qb7/greenhouse-lever-ashby-personio-jobs-scraper).
  - "source not recorded", for some shipped ones, because the project does not know where they came from.

<a id="licences"></a>

## 📄 Licences

| Part | Licence |
|---|---|
| rolecrawl's code | [MIT](../LICENCE) |
| The lists in `data/` that come from others | Their own, given under [Credits](#credits) |
| Public Sans and Newsreader, the two fonts it comes with | [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/) |
| Other software in the container images | Their own ([Licences in the image](deployment.md#licences-in-the-image)). The image whose tag ends in `-claude-code` holds Claude Code, which is Anthropic's, under [its own terms](https://code.claude.com/docs/en/legal-and-compliance) |

---

**Next:** [How the pipeline works](how-it-works.md) · [All guides](README.md)
