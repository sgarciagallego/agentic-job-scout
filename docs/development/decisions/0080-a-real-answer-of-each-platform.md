<!-- Diátaxis: explanation -->
# 0080. A real answer of each platform in the tests

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

Each job board platform is read by a file of its own ([decision 0078](0078-a-file-for-each-job-board-platform.md)). The tests gave those readers answers that we had written ourselves ([#538](https://github.com/sgarciagallego/rolecrawl/issues/538)). Such an answer has only the fields that its author knew of, so no test could show a field that a reader overlooks. The first ten real answers showed a dozen of those. Pay was never read, for one, and parts of an advert's text were left out.

[VCR.py](https://vcrpy.readthedocs.io/en/latest/advanced.html) records a real answer once and gives it back in each later test. It can be told which private data to take out before the recording is saved. The saved copy grows old. A [contract test](https://martinfowler.com/bliki/ContractTest.html) notices that: it asks the real service about once a day, apart from the other tests. rolecrawl has such a check already, the daily one of the job boards ([Scheduled audits](../releases-and-ci.md#scheduled-audits)). It keeps answers of each AI in `tests/ai/` too.

## 🎯 Decision

**1. We will keep an answer of each platform in `tests/platforms/<platform>/`,** in the form in which it was sent. It is cut to two or three adverts with every field, also those that rolecrawl does not read.

**2. `answers.toml` says how each was asked, on which day, and what its reader makes of it.** An answer written by hand says why. Breezy has one, as it refused the request. SmartRecruiters has one too: its robots.txt says no, so nothing was asked.

**3. Nobody in an answer can be recognised.** Names, email addresses and phone numbers are replaced before the commit. A test looks for the last two.

**4. One table gives every reader the same cases:** its adverts, an empty job board, a refusal and a redirect. The last is a page for people that comes as "200 OK". A platform without its answers fails it.

**5. No test looks at the age of an answer.** The daily check does that work, with the live platforms.

[Save an answer of a platform](../pipeline.md#save-an-answer-of-a-platform) has the steps.

### Rejected

| Option | Why not |
|---|---|
| VCR.py itself | It is a dependency, and it records whole answers. Some are 900 kB, and they name people |
| Answers written by hand for all | They hold what we know already, and the faults were in what we did not |
| A test that fails when an answer is a year old | It would fail with no change in the code |

## 📈 Consequences

- A field that a reader overlooks can be seen in the file beside it.
- Six tests that said the same for some platforms are gone, with the answers made up for them.
- A new platform needs a real answer, and somebody has to look for people in it. No program finds every name.
- An answer shows one company's way. What it leaves empty still needs a small answer made up in `tests/test_ats.py`.
- Users see no change, and there is nothing to do.
- It was checked against the checklists for code, fetching, personal data, documentation and contributing. No dependency is added.
