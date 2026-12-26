<!-- Diátaxis: explanation -->
# 0077. A rest that both programs keep

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

A site that gets too many requests can answer "too many requests", and say how long to stay away (`Retry-After`, [RFC 9110, 10.2.3](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3)). The guide to the sources says that nothing at that address is read until that time is over. This is not yet true in two cases ([#530](https://github.com/sgarciagallego/rolecrawl/issues/530)):

- **A run and the watcher are two programs.** Each keeps these rests in its own memory, so one can ask a site that told the other to wait. A restart forgets them too.
- **The watcher forgets each rest after an hour,** also when the site asked for a day.

On one server, over three days, runs met 165 refusals and searches for companies 2,543. The watcher met one. So the fault is rare, but it falls on Workday, which refuses most and holds many job boards.

Two established crawlers wait between requests to one site, and both set a limit to what a site can ask for. Nutch [skips a page](https://raw.githubusercontent.com/apache/nutch/master/conf/nutch-default.xml) when the Crawl-delay is over 30 seconds. Heritrix [keeps to one](https://raw.githubusercontent.com/internetarchive/heritrix3/master/engine/src/main/java/org/archive/crawler/postprocessor/DispositionProcessor.java) of up to 300 seconds. Neither of those two files names `Retry-After`, so they give no model for sharing it between programs.

## 🎯 Decision

We will keep the rests in one small file, `rests.json`, in the state folder. It holds each site's address and the time until which it is left alone.

- A program writes to it only when a site is left alone, under the lock that they share already.
- Both read it before a request, and only when the file has changed.
- A site that names no time rests for five minutes, as in a run today.
- A site that asks for more than a day gets a day, so one wrong answer cannot close a job board for good.
- An advert that you add from a resting site says when the site can be read again. You can paste the advert's text to go ahead at once.

We reject sharing the short gap between requests as well. Each request would then wait for the lock, and the watcher fetches too little for it to matter. We also reject leaving it as it is and correcting the guide, as a site's request would still be ignored.

## 📈 Consequences

- What the guide says becomes true.
- When a site asks for a long rest, a run in that time skips it and names it in the run note. Today that run would ask once more, and might get an answer.
- There is one more file in the state folder. Without it, or with a mistake in it, rolecrawl works as it does today.
- Nothing for the user to do, no setting and no breaking change.
- The docs gain a line in `files.md` and `shared-files.md`, and the sentences on the hour in the fetching checklist change.
