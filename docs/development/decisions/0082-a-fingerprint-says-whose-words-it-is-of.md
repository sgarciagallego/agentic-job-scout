<!-- Diátaxis: explanation -->
# 0082. A fingerprint says whose words it is of

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

rolecrawl keeps a fingerprint of each advert that it reviews, in `fingerprints.json` ([Edited adverts](../pipeline.md#edited-adverts)). An advert whose fingerprint differs goes to the AI again, and a tracked role is marked "Advert changed".

A fingerprint was kept under the advert's address alone. But a job feed can link straight to the employer's job board, with a shorter text of its own. Then one address has two copies in different words. A run reviewed the feed's copy, kept its fingerprint, and added that job board to the list. The next run read the job board and took the employer's words for an edit. So the review was paid for twice, and nobody had changed the advert. A second run on the same day is enough for that, as a feed is read at most every six hours.

HTTP caches know the same problem, as one address can answer in several versions. A cache keeps which request headers a stored answer was chosen by. It uses the answer only for a request whose headers match ([RFC 9111, section 4.1](https://www.rfc-editor.org/rfc/rfc9111.html#section-4.1)).

## 🎯 Decision

**1. We will keep beside each fingerprint whose words it is of.** That is `"of": "employer"`, or the feed's name, such as `"of": "remotive"`.

**2. One of the employer's is compared with the employer's copies alone.** On a day when only the feed's copy is there, it stays as it is.

**3. One of a feed's gives way to the first copy of the employer's,** and that is no edit. Until then it is compared with the copies of that feed alone, as two feeds can link to one address. An advert that moves from the feed's link to the employer's leaves the feed's fingerprint at the old link.

**4. Reviewed adverts and tracked roles share this rule,** which is `changes.compared`. It needs no request of its own.

**5. An entry without `of` is compared with every copy,** and gets its mark from the one that it matches. Every version up to 5.17.5 wrote such entries.

### Rejected

Each was tried beside the decision, over the same seven courses of runs. In six of the seven, the rule from before took a copy for an edit, or missed a real one.

| Option | Why not |
|---|---|
| No mark. When both copies are there on one day, the employer's fingerprint takes the place of the feed's | Four stay wrong. A second run within six hours has no feed's copy to compare with |
| A mark on a feed's fingerprint alone | Three stay wrong. When the job board cannot be read for a day, the feed's copy is an edit again. A feed that still has the old words hides a change by the employer |
| One mark for every feed | One stays wrong. On a day when only another feed lists the advert, its words are an edit |

## 📈 Consequences

- All seven courses are right, so such an advert is paid for once. A test holds each of them.
- **The weak spot:** a change that the employer makes before a run has read their first copy is not noticed. That is one run as a rule, and longer while their job board cannot be read. Only one more request before the review could show it. The rule from before sent it to the AI, as it did every such advert.
- An old entry with a feed's words still costs one more review when the first run after the update finds the employer's copy alone.
- When a feed stops listing an advert that another one still has, a change by the other feed is not noticed.
- 5.17.5 can read a file with the mark. It compares the fingerprint alone, as it always did, and leaves the entry as it is. So somebody can go back to it, and the entries that it writes have no mark.
- Users have nothing to do, and it is no breaking change.
- It was checked against the checklists for code, fetching, settings and documentation. No dependency is added.
