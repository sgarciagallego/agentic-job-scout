<!-- Diátaxis: explanation -->
# 0051. Three commands that answer for rolecrawl

## 🚦 Status

Accepted, 2026-12-24. It changes one part of [0003](0003-the-command-line-follows-clig-dev.md): `status` has the first `--json`. It also changes a rule in [Choosing a name](../documentation.md#choosing-a-name).

## 🧩 Context

rolecrawl works at night with nobody watching. Three questions come up again and again, and no command answers them:

- **How do things stand?** The next run, the calls used and the cards that wait for you are all known to the program, and shown nowhere together. `Status.md` cannot say that nothing is writing it.
- **Will it work?** The only check of the computer is inside `init`, after its questions.
- **Why is this job not on my board?** A run saves which rule dropped an advert, and not which entry of which setting. The documented way to find out is to search a file of JSON lines.

Other tools answer each with a command:

- `git status`, `gh status` and `systemctl status` say how things stand.
- `brew doctor`, `flutter doctor` and `npm doctor` test an installation.
- `git check-ignore -v` prints the file, line and pattern that matched ([Git](https://git-scm.com/docs/git-check-ignore)), and `npm explain` says why a package is there.

Those tools also show what to avoid. Homebrew has to tell people that they can ignore its warnings "If Homebrew is working" ([source](https://github.com/Homebrew/brew/blob/main/Library/Homebrew/cmd/doctor.rb)).

## 🎯 Decision

**We will add `status`, which reads what has already happened.** It opens with what needs you, or says that nothing does. Then come the last and next run, the watcher, the board, the AI and where the files are. It reads local files, and asks the AI's own program whether you are signed in, which is no call. So it says when a problem was last seen, and never claims that something works now. It exits 0 whenever it could answer. The same code writes the first lines of `Status.md`.

**We will add `doctor`, which tries each part now.** It groups them by what you can do with them: find jobs, rate them, draft, see them, and run every day. Each failure has one command that puts it right on this system. It changes nothing and makes no call to the AI. So it can say that you are signed in to each AI you use, and not that your plan has calls left. It exits 1 only when something you have set up cannot work. `doctor --report` prints the same for a bug report, without names, titles, addresses or values. `init` ends with the same checks, and reports them.

**We will add `why <company or link>`, which says what became of an advert.** It names every setting and entry that matched, or gives the AI's reason, and says how to let that advert through. An advert can meet other ends too, and it knows them. It may have none of your titles, or be listed twice. It may have been seen on an earlier day, or be waiting for the next run. It looks at the board, the archive, the saved verdicts and the day's files. When those files are gone, it says so. It exits 1 when it finds nothing. The run note names the setting and the entry too.

**A problem is listed only when there is something to do about it.** This holds for all three commands. An optional program that is missing is never an error.

**`status` and `doctor` answer when most commands stop,** as they do while `init` has a step left, or the settings have a mistake. These two name that as the thing that needs you.

**`status` takes `--json`,** as an AI assistant, a monitor or Home Assistant can read it. Its fields stay from one minor version to the next, and new ones may be added.

We rejected:

- **One command for both `status` and `doctor`.** One looks only at this computer, and answers at once, and the other opens connections and can take ten seconds. A script needs the first to succeed when there is a problem to report, and the second to fail.
- **A card for each dropped advert.** Hundreds of them would bury the board.
- **Letting `doctor` install or repair.** Some repairs need `sudo`, and the person should see the command first.

This was checked against the [terminal output](../checklists/terminal-output.md), [board](../checklists/board.md), [personal data](../checklists/personal-data.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- There are three more commands to learn, so `--help` groups them under one heading. `status` names `doctor` when something looks wrong.
- None of the three names is a verb, which [Choosing a name](../documentation.md#choosing-a-name) asks for. That rule gains an exception: a command that other tools have taught people keeps the name they gave it. [pnpm](https://pnpm.io/cli/why) and [Yarn](https://yarnpkg.com/cli/why) have a `why`. The exception covers `config` ([0052](0052-change-a-setting-by-command.md)) too.
- The discards file gains a key, `matched`, with the settings and entries behind the first rule that an advert broke. A run stops at that rule, so `why` works out the others from the saved advert. The key it has stays, as files from earlier versions are still read.
- Nobody has to do anything, so it is not a breaking change.
- Reference gains the three commands, the fields of `--json` and their exit codes. The row for `--json` in [Where rolecrawl departs from clig.dev](../terminal-output.md#where-rolecrawl-departs-from-cligdev) changes. The bug report form asks for `doctor --report`.
