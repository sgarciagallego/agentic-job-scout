<!-- Diátaxis: explanation -->
# 0008. Add an advert by hand

## 🚦 Status

Accepted, 2026-12-21. Changed in part by [0048](0048-a-spent-card-goes-to-the-bin.md), which puts the spent card in the bin, and by [0079](0079-one-limit-for-a-whole-answer.md), which refuses your own IPv6 network.

## 🧩 Context

A run finds only what its sources list. Users also find adverts themselves: a friend's link, a company's page, a feed that rolecrawl does not read. Without a way to add one, its notes have to be written by hand. That skips the review, the pay, the research and the board's properties.

What limits the design:

- **Obsidian's board.** The plus on a column makes a note in `Roles/`, beside the role folders. The card's title is its file name, so it cannot hold a link. Obsidian's help covers only part of how a board behaves. The rest here comes from trying it on a desktop. The mobile app is untested.
- **Trust.** A link in a synced note is untrusted input, given to a program that can reach private addresses, at home or on a server. Links from outside also reach a fetch in other ways: through redirects, careers pages and job data.
- **Shared files.** A run, the watcher and an add may write the same state file at the same time.

## 🎯 Decision

We will add an advert through one function, `add.add_advert`. The command `rolecrawl add` calls it, and so does the watcher, for a card made with the plus on To add. [The board and the watcher](../board-and-watcher.md#adverts-you-add-by-hand) follows an advert through it.

- **It takes a run's stages in order:** fetch, rules, review, pay, light research, notes.
- **It always adds the advert,** unless the tracker has it already. The user chose it, so rolecrawl advises and does not decide. The note says what a run would have left it out for.
- **The spent card stays where it is,** at Added, with a link to the role. The board's filter leaves it out.
- **When a page cannot be read, the user pastes its text.** The title is then the text's first line.
- **Every fetch of another site reaches only public addresses.** The address is checked when connecting, so the check covers redirects and DNS rebinding. The [threat model](../threat-model.md) has the rule.
- **robots.txt still applies.** The watcher fetches unattended, under the crawler's name, and pasting the text takes seconds.
- **Shared files get one lock,** held only while a file is read and written. A card that meets a busy lock three times in a row fails, because each try can repeat Claude's work.
- **A company joins the list only when it is on a job board that rolecrawl reads.**

We rejected:

- **Deleting the spent card, or moving it into the role's folder.** A sync tool can turn either into a conflict. rolecrawl deletes nothing in the vault, and a moved card would be listed as one of the role's documents.
- **Skipping robots.txt for a page the user asked for.** RFC 9309 does not address such a fetch, but the README promises sites that robots.txt is followed.
- **Adding the advert's page as a careers page.** It would only ever return that one advert. A page that lists adverts is needed, and rolecrawl cannot know one.
- **A second board view for adding.** Whether the plus there makes a note with that view's properties is untested.
- **Renaming Shortlisted to Shortlist.** Shortlisted stays ([decision 0009](0009-one-vocabulary.md)).

Three details in the code follow from this. An advert embedded on an employer's page has no Greenhouse board token in its address, so the token is read from the page's embed script. `liveness.BOARD` also serves the checks for closed adverts, so a new pattern there needs tests for both. `tracker.BEFORE_APPLYING` holds the statuses for adding, so the Applied view leaves them out.

## 📈 Consequences

- Any advert can be added, from the board or the command line. It arrives as an ordinary role.
- Anything that can write the vault can start a fetch and spend Claude calls. The one-at-a-time watcher, its pauses and `max_calls_per_day` limit what that costs.
- A site on a private address, or one reached only through a proxy, cannot be read.
- Every card on the board shows two more rows, "Advert link" and "Draft when added".
- Spent cards stay in `Roles/` until the user deletes them.
- An advert on a site that rolecrawl never reads, or whose robots.txt turns it away, needs its text pasted.
- Users who set rolecrawl up earlier get the new columns when they run `rolecrawl tracker` or accept the offer in `init`.
