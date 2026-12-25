<!-- Diátaxis: explanation -->
# 0054. Alerts for good news

## 🚦 Status

Accepted, 2026-12-24. Changed in part by [0059](0059-short-alerts-with-the-next-step.md), which gives every alert shorter words, the desktop notification after a run too. It changes a rule in the [board, notes and alerts checklist](../checklists/board.md): "An alert is sent only when someone has to act".

## 🧩 Context

rolecrawl sends an alert when something is wrong, and none when something is ready. After a run, Linux and macOS show a desktop notification that sums it up. Windows shows nothing, and nothing goes to `notify_url`. So someone with a server or a Windows computer has to go and look. The same is true of a draft, which takes several minutes: the watcher writes "is ready to apply" in its log and tells nobody.

GNOME's guidelines name finished work and new content as what notifications are for. They also ask for a way "to disable and/or reduce the number of notifications" ([GNOME](https://developer.gnome.org/hig/patterns/feedback/notifications.html)). A field experiment with 237 people tried fewer alerts. Those who got them in three batches a day reported less stress. Those who got none reported more anxiety ([Fitz and others, 2019](https://scholars.duke.edu/publication/1402953)). It is one study, and people reported on themselves.

An alert to `notify_url` can pass through a service that someone else runs. Today it names a role only when that role needs you.

## 🎯 Decision

**We will send two more alerts.** Someone has to decide about a new role, or read a draft, so each asks for an act. The rule becomes: an alert is sent when someone has something to do or to decide.

- **New roles:** one to `notify_url` for a run that added any, with how many and how many are rated High. A run that added none sends nothing. It names no company, as a daily list of where someone may want to work is not for a stranger's server.
- **Drafts:** one to `notify_url` and the desktop when the watcher has no more drafts it can write, so three cards make one alert. A draft that failed has its own alert, as now. It names the role when there is only one, as the alert for a failed draft does.

**The desktop notification at the end of a run stays as it is.** It is how some people know that the run took place.

**What you start yourself at a terminal sends neither,** as you see it end.

**A new setting, `notify_about`, says which alerts you want.** Its values are `problems`, `new roles` and `drafts`, and all three are on by default. The desktop notification after a run follows `new roles`. An empty list means no alerts at all. `init` does not ask for it, as the default suits most people. Nor does it ask for `notify_url`, which acts as a password.

We rejected an alert for each role. It would interrupt a person several times for one decision, which they make on the board.

This was checked against the [board, notes and alerts](../checklists/board.md), [settings](../checklists/settings.md), [personal data](../checklists/personal-data.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Someone who has set `notify_url` gets one or two more messages on some days, without having asked. The release says so, and `notify_about = ["problems"]` stops them. Nobody has to do anything, so it is not a breaking change.
- Without `problems`, a stopped run sends no alert, and the setting's description says so. On Linux, systemd still shows its own notice when a scheduled run fails.
- `heartbeat_url` is not affected.
- [Alerts](../../alerts.md) and [Reference](../../reference.md#alerts) gain the two alerts, and [Configuration](../../configuration.md) the setting.
