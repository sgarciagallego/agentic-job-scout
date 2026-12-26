<!-- Diátaxis: explanation -->
# 0081. A hidden code says which computer a stop is of

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

Two computers can share a vault through a sync tool, and both write in the one `Status.md` beside the tracker. A run or a watcher stops when a list of yours on its computer has a mistake. The other computer can have that list right. So only the one that it stopped on can tell when the stop is over.

Until now a computer took a stop for its own when it had the same words as the last one that it wrote. Trials with two made-up homes showed three faults:

- **Two runs that stop in the same minute, for the same list, write the same words.** The computer whose list is right then calls the other's stop over, and the note says that nothing needs you.
- **A run that ends well takes the last stop away,** whoever wrote it.
- **A watcher that cannot start has no line of its own.** The other computer's watcher writes "Nothing needs you" over what it said.

How established tools do it:

- **systemd** gives each computer a random ID. It is "confidential", and "must not be exposed in untrusted environments" ([machine-id](https://www.freedesktop.org/software/systemd/man/latest/machine-id.html)).
- **Obsidian** hides what stands between two `%%` when a note is read. Its editor shows it ([Obsidian](https://obsidian.md/help/syntax)).

## 🎯 Decision

**We will end the line of such a stop with a hidden comment, such as `%%computer 1f3a9c%%`.** Every reader in rolecrawl takes it off first, so no command, alert or report shows it. Only this form counts, at the end of the line, or the one that an earlier version makes of it (`%\%computer 1f3a9c%\%`).

**The code is random, and never the computer's name.** A vault can be shared with somebody, and a name can say whose computer it is. rolecrawl makes the code once, and keeps it in `status.json` in its state folder.

**Two lines have one, and only their own computer takes them away:**

- **"Last attempt",** for a run that stopped for one of that computer's own files. That is a list, your copy of a prompt, your evidence file or a damaged saved file. Its next run that ends well takes the line away. For a list or a saved file, a look counts it as over once the file is right. Any other reason, such as no network, has no code.
- **"A watcher cannot start",** for a list of yours. It goes when that computer's watcher starts, or once it is two days old. The watcher is tried again every half minute, and each write is a revision for a sync tool. So it looks at the note once an hour, and writes its line again when it is not there. For a day, it leaves the line of another computer, or two that cannot start would write over each other.

**A stop of another computer goes after a week.** The code is lost with `status.json`, and a computer would then take its own stop for another's for good. The clocks of two computers can be hours apart, so a time ahead counts as one behind does.

We rejected:

- **Both lines once for each computer.** The note would grow, for two that are seldom wrong at the same time.
- **Seconds in the time.** Two runs that a timer starts can still stop in the same one.
- **The system's own ID.** It is confidential, and each system keeps it in another place.

## 📈 Consequences

- Nothing is breaking. A line without a code is read as before.
- An earlier version on the other computer shows the comment as text, and drops the line about the watcher.
- A computer that you no longer use can leave its last run's stop in the note for a week. `status` says that you can delete the line.
- Only the last stop of each kind is kept. When two computers stop, the first one's shows again at its next run, or for a watcher within a day.
- One computer alone has the line about the watcher too, beside the name of the list. It is as true there.
- Two computers with the same `status.json` would have the same code. So [the move to a server](../../server-extras.md#move-from-your-own-computer) leaves that file out.
