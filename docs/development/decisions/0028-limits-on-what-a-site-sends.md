<!-- Diátaxis: explanation -->
# 0028. Limits on what a site sends, and runs that keep what they have done

## 🚦 Status

Accepted, 2026-12-22. Changed in part by [0079](0079-one-limit-for-a-whole-answer.md), which counts the whole answer and not the body alone.

## 🧩 Context

A run reads thousands of adverts from sites it does not control, with nobody watching. A site can send too much, send it too slowly, or send something in a form nobody planned for. Claude can go out of reach in the middle of a run. Without a rule for each, one of them stops the whole run, or makes it start again from nothing.

A time limit on each read is not a limit on the whole answer. Requests says of its own that it is "not a time limit on the entire response download" ([Requests](https://raw.githubusercontent.com/psf/requests/main/docs/user/quickstart.rst)).

Scrapy, an established crawler, limits both. Its defaults are 180 seconds for a download and 1 GiB for a body, and "Bigger responses are aborted and ignored" ([Scrapy](https://raw.githubusercontent.com/scrapy/scrapy/master/docs/topics/settings.rst)). OWASP asks applications that use a language model to "Set timeouts and throttle processing", and to keep "partial functionality rather than complete failure" ([LLM10](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md)).

## 🎯 Decision

**We will limit each answer and each advert.**

| Limit | Value | Why this value |
|---|---|---|
| Time for one answer's body, a robots.txt included | 120 seconds | A job board of 5 MB then needs 0.35 Mbit/s, so a slow home connection passes |
| Size of one answer | 50 MB, as before | It is well above a whole job board |
| Text of one advert, without its tags | 200,000 characters | The review shows Claude the first 14,000 of them |
| A company, a title, the pay or the employment | 500 characters, then it is cut | Several rules take longer the longer these are. No honest one comes near |
| A place | 5,000 characters, then it is cut | One that names every country takes about 3,000 |
| A link | 5,000 characters. An advert with a longer one is left out | A link that is cut leads nowhere |
| Folder or file name | 255 bytes. A longer one is cut to 240 | Linux file systems stop at [255](https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/limits.h). The rest is room for a suffix |

An answer over its limit counts as no answer. The log names the site, and the next run asks again. Markup is read in one pass, so the time it takes grows only with its length.

**We will leave out an advert that cannot be read, and keep the others.** The log says how many were left out and from which source. A source with none that can be read counts as down. A job board with one left out closes no tracked role that day, as that advert may be the role's own. Control characters are removed, as YAML does not count them as printable ([YAML 1.2.2](https://raw.githubusercontent.com/yaml/yaml-spec/main/spec/1.2.2/spec.md)). The bytes that Windows-1252 uses for the euro sign, quotation marks and dashes are put right first. Text in any language stays, but for U+200C and U+200D in an advert's text. Hidden text can use those two. Keeping them would make adverts already reviewed look edited, and each would be paid for again.

**We will keep what a run has paid for.** When Claude goes out of reach, no other review starts and those under way are waited for. The run adds the roles found and remembers only the adverts it reviewed. Then it stops with the reason, exit code 1 and the alert, and `Status.md` says so. On a full disk, the reviews of roles already written and of adverts that need no note are remembered too.

We rejected:

- **A setting for each limit.** Nobody would know what to set, and the values leave room.
- **Cutting an advert before its tags are removed.** A picture inside the markup could use up the whole allowance.
- **Leaving a slow site alone for the rest of the run.** Many employers share one address, so one slow answer would cost all their adverts.
- **Turning an odd value into text.** A link that is a list would become a link that does not exist.
- **Saving each verdict as it arrives.** It would keep the reviews of a run that is killed, but every review would then write to a shared file.
- **Finishing such a run with exit code 0.** Nobody would hear that adverts were left.

This was checked against the [fetching](../checklists/fetching.md), [prompts](../checklists/prompts.md), [vault writes](../checklists/vault-writes.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and a user has nothing to do.
- On a very slow connection, a large job board can count as no answer every day. The log names it.
- The time limit is for each answer. A slow site that a run asks several times takes that long each time.
- The headers before an answer's body have only the limit on each read. So have the lines between the parts of a body sent in chunks, and those after it, as Python's `http.client` reads them by itself. The watcher stops a run it started after 150 minutes, which covers all of these there.
- A run that stops partway ends by itself, so the watcher does not start it again that day. Only a run that was cut off is repeated.
- A run that is killed while it reviews still loses that run's reviews.
- A run can now add roles and still end as a stop. A script that reads the exit code must allow for that.
- Running and fixing it gains an entry for each new message. The threat model and the fetching checklist gain the limits.
