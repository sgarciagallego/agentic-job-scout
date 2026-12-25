<!-- Diátaxis: explanation -->
# 0059. Short alerts with the next step

## 🚦 Status

Accepted, 2026-12-25. It changes the words of the alerts in [0054](0054-alerts-for-good-news.md), and of the desktop notification after a run, which that note kept as it was. When an alert is sent, and to whom, stays the same.

## 🧩 Context

rolecrawl has some twenty alerts, on the desktop and at the address in `notify_url`. Each carried the whole reason, as the terminal and the logs have it. Many ran past 240 characters, and some past 300. A lock screen shows the first line or two, so the part that said what to do was often cut off. "A draft needs you" did not say what had happened, and "4 new roles" left how many were worth a look to the message.

Guidelines agree on most of it:

- **The title carries the news.** "The notification should be understandable from the title alone" ([GNOME](https://developer.gnome.org/hig/patterns/feedback/notifications.html)).
- **Both are short.** Android asks for a title that "doesn't exceed 30 characters" ([Android](https://developer.android.com/design/ui/mobile/guides/home-screen/notifications)). Microsoft allows a title of "no more than 48 characters (in English)" and a text of "no more than 200 characters (in English)", "without repeating the information in the title" ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-notif), a page written for Windows 7).
- **It speaks of what the person wants to do,** "in terms of user goals instead of technological issues" (the same page).

They disagree on whether to say what to do:

- **For:** "All error messages must be actionable" ([KDE](https://develop.kde.org/hig/status_changes/)). "Every page should be actionable" ([Google](https://sre.google/sre-book/monitoring-distributed-systems/)). "Merely stating the problem is also not enough; offer some potential remedies" ([Nielsen Norman Group](https://www.nngroup.com/articles/error-message-guidelines/)).
- **Against:** "avoid telling people what to do because it's hard for people to remember such instructions after they dismiss the notification" ([Apple](https://developer.apple.com/design/human-interface-guidelines/notifications.md)).

Nielsen Norman Group sorts notifications by whether the person has to act ([Indicators, validations and notifications](https://www.nngroup.com/articles/indicators-validations-notifications/)). It also advises linking "a concise error message to a page with supplementary material".

## 🎯 Decision

**An alert says what happened, why in a few words, and one next step.** The title says what happened. The message does not repeat it. When nothing is needed, the message says that rolecrawl goes on by itself: "The next run tries again."

**It never promises more than is true.** When something waits for the person, the alert says "Once that is fixed, the next run catches up." A test holds each fault of an AI to the right one of the two.

**The title has at most 48 characters, "rolecrawl: " included, and the message at most 200,** with a role's name of ordinary length in it. A test sends every alert that the program can build, and holds each to both. It fails too when a new function sends an alert, or writes a short form, that it does not try.

**We keep the next step, against Apple's advice.** Its reason is that people forget instructions, and it holds for a list of them. Ours is one step, and none has to be remembered. The rest waits in a place that stays: `Status.md`, the card's `why_failed`, the Log in the role's `Application` note, or a log. An app can also open the right screen when its notification is tapped. rolecrawl has no app, so without the step the person has nowhere to start.

**We keep "rolecrawl: " in the title.** Apple and Android leave the name out, as the system shows which app speaks. Here the system shows ntfy, Home Assistant or the program that ran a script. It takes 11 of the 48 characters, so some titles are longer than Android's 30.

**The long text stays where it was.** The terminal, the logs, the notes and `heartbeat_url` have the same words as before. What an alert leaves out has to be in one of them, and a test checks that for each kind.

**A reason carries its short form with it.** `names.Reason` is a text with a second one, `short`, for an alert. `names.short` gives that one, or other words when there is none. So the two are written side by side, and what sends an alert does not choose between reasons. A file that keeps a reason for later keeps `short` beside it. A file from an earlier version has none, and the alert then says where to look.

**An alert holds nothing from a value in the settings, no path to the vault, and none of an AI's own words.** It can name a setting, a role, a card and the status typed on it. So it says "Your evidence file" and "no model of that name". Numbers may stay, such as the pages a CV may have.

**"A draft needs you" becomes "A draft failed",** the name of its column. The other fixed titles stay. A run's title gains how many new roles are rated High, on the phone and on the desktop.

We rejected cutting the long text at a set length, as the step to take comes last in it. We rejected a second table of short texts, looked up by the long one: a change to one would lose the other without a word.

This was checked against the [board, notes and alerts](../checklists/board.md), [personal data](../checklists/personal-data.md), [prompts and models](../checklists/prompts.md), [vault writes](../checklists/vault-writes.md), [code](../checklists/code.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- An alert can be read whole on a lock screen, and says what to do first.
- It says less. Which board gave no answer, or which note is held open, takes a look at the place it names.
- Someone who filters alerts by their words, in Home Assistant for example, has to change "a draft needs you" to "a draft failed". A filter on "new roles" still matches. The settings, the address and the form of the message stay as they are, so it is not a breaking change.
- Whoever adds a reason that an alert can give writes two texts. The test names the ones that are too long.
- On Linux, two of the alerts are in a systemd unit. They change when the schedule is set up again.
- [Reference](../../reference.md#alerts), [Alerts](../../alerts.md) and [Troubleshooting](../../troubleshooting.md) quote the new words, and the [board checklist](../checklists/board.md) has the rule.
