<!-- Diátaxis: explanation -->
# 0078. A file for each job board platform

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

rolecrawl reads the job boards of 12 platforms. Their readers were in `collect.py`, with the job feeds, the reading of one advert and a run's second try: 1,566 lines in all ([#534](https://github.com/sgarciagallego/rolecrawl/issues/534)). Platforms change their form without notice. Whoever mends a reader had to find it among the others first.

The checks go by the names of files. `check_change.py` holds a list of the modules that fetch, and a `feat` in one of them is an Ask change. A new platform in a file of its own would pass it unseen until someone added the file to the list.

[JobSpy](https://github.com/speedyapply/JobSpy), which reads job sites too, has a folder for each site. In rolecrawl, many checks look for `src/rolecrawl/*.py` and in no folder under it ([decision 0075](0075-moved-code-keeps-its-checks.md)).

## 🎯 Decision

**1. Each platform has a file, `ats_<platform>.py`.** `read` gives every advert of one company's board. Where a platform can be asked for one advert alone, `posting` does that.

**2. What the readers share is in two modules.** `sources.py` has what a source answered, and `wanted_jobs.py` what the settings ask for. A reader imports neither `collect.py` nor another reader.

**3. The checks know a platform's file by its pattern, `ats*.py`.** `check_change.py` and `areas.toml` use it. So a platform that is added later owes the checklist for fetching from its first line.

**4. The daily check of the job boards names the platform's own file** in what it finds, and no longer `collect.py`.

### Rejected

| Option | Why not |
|---|---|
| A folder for the platforms | It would hide them from the checks that look in `src/rolecrawl/` alone |
| Each file by its name in `check_change.py` | A new platform is the change that most needs the checklist, and the one that a list misses |
| One file with every reader and nothing else | It would still have some 550 lines on 12 subjects that share nothing |

## 📈 Consequences

- A broken platform is mended in one short file, of 26 to 113 lines.
- A new platform needs a line in a few lists beside its file. [The page on the pipeline](../pipeline.md#when-a-platform-changes-or-a-new-one-comes) says which.
- Users see no change, and there is nothing to do.
- It was checked against the checklists for code, fetching, contributing and documentation. No dependency is added.
