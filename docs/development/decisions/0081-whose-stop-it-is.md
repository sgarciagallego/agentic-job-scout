<!-- Diátaxis: explanation -->
# 0081. A hidden code says which computer a run stopped on

## 🚦 Status

Proposed

## 🧩 Context

Two computers can share a vault through a sync tool, and both write in the one `Status.md` beside the tracker. When a run stops for a list of yours with a mistake, its "Last attempt" line says so. Once the list is right, the stop is over. Only the computer that it stopped on can tell.

Until now a computer took the line for its own when it had the same words as the last one that it wrote. Trials with two made-up homes showed two faults:

- **Two that stop in the same minute, for the same list, write the same words.** The one whose list is right then calls the other's stop over, and the note says that nothing needs you.
- **A run that ends well takes the line away,** whoever wrote it.

How established tools do it:

- **systemd** gives each computer a random ID. It is "confidential", and "must not be exposed in untrusted environments" ([machine-id](https://www.freedesktop.org/software/systemd/man/latest/machine-id.html)).
- **Obsidian** hides what stands between two `%%` when a note is read. Its editor shows it ([Obsidian](https://obsidian.md/help/syntax)).

## 🎯 Decision

**We will end that line with a hidden comment, such as `%%computer 1f3a9c%%`.** Every reader in rolecrawl takes it off first, so no command, alert or report shows it.

**The code is random, and never the computer's name.** A vault can be shared with somebody, and a name can say whose computer it is. rolecrawl makes the code once, and keeps it in `status.json` in its state folder.

**Only a stop for files of that computer's own has one:** a list of yours, or a saved file that is damaged. Any other reason, such as no network, is not over by a look at a file.

**A line with another computer's code stays when a run ends well here.** That computer's next run takes it away. Until then `./rolecrawl status` says "on another computer", and where to look.

We rejected:

- **A line for each computer.** One that you no longer use would leave its line for good, and the note would grow.
- **Seconds in the time.** Two runs that a timer starts can still stop in the same one.
- **The system's own ID.** It is confidential, and each system keeps it in another place.

## 📈 Consequences

- Nothing is breaking. A line without a code is read as before.
- An earlier version on the other computer shows the comment as text at the end of the reason.
- A computer that you no longer use can leave its last stop in the note. `status` says to delete the line.
- Only the last stop is kept. When both computers stop, the first one's shows again at its next run.
