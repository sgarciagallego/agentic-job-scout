<!-- Diátaxis: how-to -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · 5 minutes to read

# What rolecrawl looks for

Change the job titles, the places, the kinds of work and the companies that rolecrawl looks for.

<a id="before-you-begin"></a>

## 📦 Before you begin

What you look for is in your settings, `config.toml`, in `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows ([how to open it](your-files.md#open-your-settings)). Change it in one of two ways:

- **Answer again.** `rolecrawl init` shows your answers on one page, with your titles, field and places. Type the number of the one to change.
- **Edit the file.** Each setting is there with a comment. If its line starts with a `#`, take that out.

A change counts from the next run. `rolecrawl run` starts one now, and "Kept out by your rules" in its [run note](daily-use.md#the-run-note) names the jobs like yours that a rule dropped. The jobs on your board stay.

<a id="job-titles-and-words"></a>

## 🔎 Job titles and words

Your titles are a line of `rolecrawl init`. For the words that drop a title, `rolecrawl init --only jobs` asks again, and shows those it has seen most. In `config.toml`, these are lists:

```toml
job_titles = ["learning designer", "instructional designer*"]
search_terms = ["learning designer", "instructional designer"]
```

| You want | Change |
|---|---|
| More jobs, or other ones | `job_titles`. A title has to contain one of these |
| Job feeds to be asked for them as well | `search_terms`, in plain words. `rolecrawl init` keeps it in step with your titles, and an edit by hand does not |
| To lose a kind of title, such as "junior" | `title_exclude` |
| To keep a title of yours that such a word drops | `core_titles`, for the titles that plainly name your work |
| Only adverts that name a skill of yours | `advert_must_mention` |

An asterisk stands for any ending, so `"engineer*"` finds "engineer" and "engineering". [Word lists](configuration.md#word-lists) has the rest of what you can write, and [What to search for](configuration.md#what-to-search-for) every setting.

### Work outside software

Any job title works, such as `"nurse*"`. Set `field` as well, in a few words such as `"community nursing"`, as the AI rates each advert by it. The companies that rolecrawl starts with are mostly for software jobs, so [add those that hire in your field](#a-company-or-a-careers-page).

<a id="contract-part-time-or-internship-work"></a>

## 💼 Contract, part-time or internship work

rolecrawl looks for permanent work until you say otherwise.

1. List every kind that you would take:

   ```toml
   employment_types = ["permanent", "contract"]
   ```

2. Run `rolecrawl init`. It names each word of yours that still drops such work, like `contract*` in `title_exclude`, and offers to take it out.
3. Run `rolecrawl run`.

Adverts that a rule dropped before are read again if they are still open. One that your AI assistant turned down is not, unless its text changes.

A day rate is shown as the advert gives it, with the most it can come to in a year in the role's note. It gets no estimate from the market.

<a id="places"></a>
<a id="remote-work-and-towns-you-can-reach"></a>

## 📍 Remote work, and towns you can reach

| You want | Set |
|---|---|
| Remote work only | `work_setup = ["remote"]`, as it is from the start |
| Hybrid or on-site work too | Add `"hybrid"` or `"on-site"` to `work_setup` |
| Office jobs only where you can get to | `commutable`, with each town, such as `["Leeds", "Bradford"]` |
| Few office days | `office_days_max`, from 1 to 5 days a week |

A hybrid or on-site job is dropped when it is in none of your `commutable` towns, so name them all.

<a id="a-second-country"></a>

## 🌍 A second country

`country` is where you live, and takes one country. For work elsewhere, it depends on the job:

| Work | What to do |
|---|---|
| Hybrid or on site, across a border that you can cross | Add the town to `commutable`, such as `["Dublin", "Newry"]`, and the kind to `work_setup` |
| Remote, and open to your country too | Nothing. It is kept wherever the employer is |
| Remote, but only for people who live there | Not possible. Most are dropped, as `country` says that you do not |
| A move to that country | Set `country` to it. Jobs open only to your present country are then dropped |

Leave `locations_ok` alone, as it replaces the whole list of places. Whether you may work there is for you to check, and `right_to_work` puts it on your CV.

<a id="a-company-or-a-careers-page"></a>

## 🏢 A company or a careers page

Add the company to `watchlist` in `config.toml`, and every run looks at its careers page:

```toml
watchlist = [
  { name = "Example Ltd", careers_url = "https://example.com/careers" },
]
```

Then run `rolecrawl init`, which names any mistake. rolecrawl can read a page on a job board it knows, or one with the hidden labels (`JobPosting`) made for search engines.

- **A page with neither** goes in [`manual_check`](configuration.md#extra-sources), and the run note links it for you every day.
- **A page on a site that turns programs away,** such as SmartRecruiters or LinkedIn, is [never read](known-limits.md#jobs-it-can-miss).

<a id="add-a-job-board-by-its-name"></a>
<a id="company-lists"></a>

### Add a job board by its name

A company's job board can go in your own list of job boards instead, which rolecrawl also fills by itself.

1. Find the company's name, or slug, in the address of its careers page.
2. Open `~/.local/share/rolecrawl/companies.json`, or `%LOCALAPPDATA%\rolecrawl\data\companies.json` on Windows. If it is not there, make it with `[]` in it.
3. Add the job board inside the brackets, with a comma between two of them:

   ```json
   [{"ats": "ashby", "slug": "example"}, {"ats": "lever", "slug": "example-two"}]
   ```

| Job board | The slug is |
|---|---|
| `ashby`, `greenhouse`, `lever`, `workable` | After `jobs.ashbyhq.com/`, `boards.greenhouse.io/`, `jobs.lever.co/` or `apply.workable.com/` |
| `personio`, `teamtailor`, `breezy`, `recruitee` | Before `.jobs.personio.de`, `.teamtailor.com`, `.breezy.hr` or `.recruitee.com` |
| `hibob`, `pinpoint` | Before `.careers.hibob.com` or `.pinpointhq.com` |
| `workday` | `tenant/wdN/site`, from `tenant.wdN.myworkdayjobs.com/site` |

A job board whose slug is wrong is under Sources in the run note, as giving no answer. When its platform is misspelt, `rolecrawl status` names it. [Company lists](development/pipeline.md#company-lists) says what a slug may hold.

---

[All guides](README.md)
