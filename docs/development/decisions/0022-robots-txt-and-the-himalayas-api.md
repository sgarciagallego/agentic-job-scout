<!-- Diátaxis: explanation -->
# 0022. A robots.txt parser of our own, and the Himalayas API on its own terms

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

The README says that each site's robots.txt is followed as [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.txt) says. Python's `urllib.robotparser` reads the file, and what it does depends on the version. Before 3.13.14 and 3.14.5, `*` and `$` were plain characters, and the first matching line won instead of the longest. Ubuntu 24.04 and Debian 13 ship such versions. Newer ones still misread `&` and `=` beside a wildcard, a byte order mark, and a `Crawl-delay` between two names.

[Himalayas](https://himalayas.app/api) publishes a public API for others to use. Its robots.txt has `Disallow: /jobs*&page=`, which covers the API's own search address. So a parser that is right would turn rolecrawl away from an API it may use.

The API's terms say "Use the applicationLink for every Apply button, unchanged." rolecrawl replaces a job feed's link with the employer's own advert when it finds one.

## 🎯 Decision

**We will read robots.txt with a small module of our own,** `src/rolecrawl/robots.py`, with the standard library only. It gives the same answer on every Python. Its tests hold the RFC's own examples. The longest rule wins, and an allow wins a tie. It keeps only the rules for rolecrawl and for `*`, each once. It uses no regular expression for a site's patterns. So the worst file we could build takes under half a second and 15 MB.

**Where a rule or an address can be read in two ways, the site's wish wins.** A `Disallow` for `/a%2Fb` closes `/a/b` too, and an `Allow` for it opens only itself. A path with `..` or `//` in it is checked as it is sent, and as a server may tidy it.

**We will read Himalayas' search API under its published terms.** `documented_apis` in `data/hosts.toml` gets an entry for `/jobs/api/search`, as Remotive has. The shipped entries are used beside the user's own, so an older copy of the file needs no change. Its web pages still follow robots.txt.

**We will keep the Himalayas link as the one to apply with.** It stays the role's `advert`, on the board and in every note. When the employer has the same advert on its own job board:

- the advert's text, pay and place are read from there
- the role's `Index` shows it as a second link, "Employer's own page"
- that job board says whether the role is still open
- the employer's copy counts as the same role, so it is not added twice

We rejected:

- **Raising the lowest Python.** It is a breaking change, it shuts out two current Linux releases, and it leaves the faults that remain.
- **Saying in the README that the rules are followed in part.** rolecrawl would still fetch what a site asks it not to.
- **A new property for the employer's page.** The link in `Index` is enough for a reader and for the program. A property would change every role note and the board.
- **Leaving Himalayas out.** Its terms allow this use.

This was checked against the [fetching](../checklists/fetching.md), [vault writes](../checklists/vault-writes.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Some pages that an older Python let through are now left alone, and some that it refused are read.
- An address of over 2,000 characters is refused on a site that has rules, because comparing it with every rule takes time.
- A user cannot take a shipped API out of `documented_apis` with their own copy of the file.
- An application to a Himalayas role goes through Himalayas, even when the employer has a form of its own.
- If you delete the "Employer's own page" line from a role's `Index`, rolecrawl can no longer check whether that role is open.
- Notes written earlier keep the link they have.
- The project now maintains about 150 lines that Python's library would otherwise hold.
