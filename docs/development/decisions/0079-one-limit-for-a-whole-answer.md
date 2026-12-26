<!-- Diátaxis: explanation -->
# 0079. One limit for a whole answer, and no way to your own network

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

rolecrawl opens addresses that it finds in adverts, on careers pages and in redirects. [Decision 0028](0028-limits-on-what-a-site-sends.md) limits the time for an answer's body, and [decision 0008](0008-add-an-advert-by-hand.md) lets a fetch reach only public addresses. Trials with made-up sites found ways round both ([#539](https://github.com/sgarciagallego/rolecrawl/issues/539)):

- The time for connecting, the headers and the redirects was not counted. A name with 20 dead addresses took 200 seconds, and headers sent a byte at a time had no end.
- With IPv6, each device at home can have a public address. So "public" did not mean "outside your home".
- A link could name the port of another service, such as 25 for email.

Established tools draw these lines too:

- **curl** counts "the maximum time in seconds that you allow each transfer to take". It starts again when a transfer is retried ([curl](https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/max-time.md)).
- **Browsers** refuse a list of ports that belong to other services ([Fetch](https://fetch.spec.whatwg.org/#port-blocking)).
- **IPv6** gives the first 64 bits of an address to the network, and the rest to the device ([RFC 4291, section 2.5.4](https://www.rfc-editor.org/rfc/rfc4291.txt)).

## 🎯 Decision

**We will give one whole answer 120 seconds.** That counts connecting to every address of a name, the headers, the body and each redirect on the way. The pauses that rolecrawl makes for a site's sake do not count. A second try after "too many requests" has 120 seconds of its own.

**We will treat this computer and its IPv6 network as private.** An address on the same first 64 bits is refused. The system says which address it would send from, so nobody is asked.

**We will refuse the ports that browsers refuse,** with the same list.

The [threat model](../threat-model.md) and the [fetching checklist](../checklists/fetching.md) hold the rules.

We rejected:

- **A clock in a thread of its own that closes the connection.** Every request would need one more thread.
- **Allowing ports 80 and 443 alone.** Some employers' careers pages are on another, such as 8080.
- **Asking a service for your router's public IPv4 address.** It would tell somebody else that you run rolecrawl. That address stays open, and the threat model says so.

This was checked against the fetching, code, vault writes, terminal output, documentation and contributing checklists.

## 📈 Consequences

- Nothing is breaking, and a user has nothing to do.
- Looking up a name, sending a request and the first exchange of HTTPS keep a limit of their own for each step.
- Python's `http.client` reads headers by itself. So the limit sits below its buffer, and a test on each supported Python holds it there.
- On a rented server, the same 64 bits can belong to several customers. A job site next to yours there would be refused. The log says so.
