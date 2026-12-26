<!-- Diátaxis: reference -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · 7 minutes to read

# Alerts

rolecrawl tells you once about each thing that you have to do or decide, such as a run that stopped or a draft to read. If you got one and want to know what to do, look it up under [Every alert](#every-alert).

Linux and macOS show alerts by themselves. For your phone, or on Windows, set up one of the ways below.

<a id="being-told-when-something-needs-you"></a>
<a id="on-your-phone"></a>

## 📱 On your phone

[ntfy](https://docs.ntfy.sh/publish/) is an app that shows you what is sent to a topic, which is a name you make up.

1. Think of a topic that nobody could guess, as whoever knows it can read your alerts. Subscribe to it in the ntfy app.
2. Put it in `config.toml`, in place of `your-topic`. That file is in `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows ([how to open it](your-files.md#open-your-settings)):

   ```toml
   notify_url = "https://ntfy.sh/your-topic?tpl=yes&t={{.title}}&m={{.message}}"
   ```

3. On Linux or macOS, send yourself a test, with your own address in the last line:

   ```sh
   curl -g -H "Content-Type: application/json" \
     -d '{"title": "rolecrawl test", "message": "It works", "text": "rolecrawl test: It works"}' \
     "<your notify_url>"
   ```

It should reach your phone within a few seconds. An alert that cannot be sent leaves a line in the log, and stops nothing. If you run an ntfy server of your own, use its address in place of `https://ntfy.sh`.

<a id="in-a-chat-or-home-assistant"></a>

## 💬 In a chat or Home Assistant

`notify_url` can be any web address that takes a message. Each alert is sent there as one piece of JSON: `{"title": "...", "message": "...", "text": "title: message"}`.

| Service | Set `notify_url` to |
|---|---|
| A chat with a webhook in the Slack style | The webhook's address. It shows `text` |
| Home Assistant | `http://your-server:8123/api/webhook/a-long-random-string` |

Home Assistant also needs an automation, with your own webhook ID and your phone's action in it:

```yaml
alias: Job search alert
triggers:
  - trigger: webhook
    webhook_id: a-long-random-string
    allowed_methods: [POST]
    local_only: true
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "{{ trigger.json.title }}"
      message: "{{ trigger.json.message }}"
```

Your phone's action is under Developer tools, Actions, and has the phone's name in it. With a wrong name, nothing arrives and nothing says so. Make the webhook ID long, as it is the only secret.

If Home Assistant does not take the automation as it is here, build it in its editor: the format changes between versions.

<a id="desktop-alerts"></a>
<a id="on-your-computer"></a>

## 💻 On your computer

| System | What you need |
|---|---|
| Linux | `libnotify`, which most desktops have. Alerts show rolecrawl's mark, a white heron on an orange square |
| macOS | Nothing. No one has tried it on a real Mac yet |
| Windows | rolecrawl shows no alerts there. Set `notify_url`, as [for your phone](#on-your-phone) |

If alerts on Linux have no mark, run `rolecrawl schedule` again. On a server or in the container there is no desktop, so set `notify_url`.

<a id="choose-what-you-hear-about"></a>

## 📣 Choose what you hear about

You hear about everything until you say otherwise. For less, list what you want in `config.toml`:

```toml
notify_about = ["problems", "drafts"]  # nothing about new roles
```

`"new roles"` is the end of a run, and `"drafts"` a draft that is ready. Every other alert is one of the `"problems"`. The list counts for your desktop and for `notify_url`.

An alert about one draft, card or note has the role's name in it, which a lock screen shows. One about new roles, or about several drafts, has no names.

<a id="every-alert"></a>

## 🔔 Every alert

An alert gives the reason in a few words. The whole reason is in the card or the note that it names, or in `Status.md` beside your board.

### About a run

| Alert | What it means | What to do |
|---|---|---|
| "The run stopped" | It says why, such as no network or vault, your AI assistant out of reach, or over 150 minutes gone | Put that right. The next run reads what this one left |
| "The run could not start" | On Linux, on the desktop alone: rolecrawl or its Python is not where the schedule looks for it | Run `rolecrawl schedule` again |
| "Your settings need fixing" | `config.toml` or a list of yours has a mistake. No run starts, and the board keeps your earlier settings | Correct the settings or the file that it names |
| "Your lists need fixing" | [Your own copy](customising.md#lists) of a list has a mistake, and a run or the watcher cannot start without it | Correct the file it names, as `Status.md` says. Then, with cron run `rolecrawl watch`, and on Windows `rolecrawl schedule` |
| "4 new roles, 2 rated High" | A run added them. A desktop hears of every run, also with "No new roles today" and what closed | Look in Shortlisted |

### About a draft

| Alert | What it means | What to do |
|---|---|---|
| "Draft ready", or "3 drafts ready" | They are in Ready to apply. It comes once no other can be written | Read them |
| "A draft failed" | The role's card is in Draft failed | Read the top of its `Application` |
| "Drafting is waiting" | The AI is out of reach: your sign-in, a usage limit, the month's budget or the day's calls | Put right what it names. The cards go on by themselves |

### About a card or a note

| Alert | What it means | What to do |
|---|---|---|
| "Adding is waiting", or "Drafting and adding are waiting" | The AI is out of reach, or a check stopped it, such as an `Evidence.md` that is not filled in | Put right what it names. The cards go on by themselves |
| "An advert could not be added" | The card is in Add failed. Several make one alert: "5 adverts could not be added" | Read `why_failed` on the card, and move it back into To add |
| "A company was not researched again" | A role that you moved back into To add keeps the research it had | Read why in the Log in its `Application` |
| "New research is waiting" | For 10 minutes, a role's notes could not be written | Close the note in other programs, or make room on the disk |
| "A card is being skipped" | rolecrawl cannot read one of that role's notes. The other cards go on | Correct what it names in the note |
| "A card cannot be archived" | On Windows, another program has had the role's folder open for 2 hours | Close that program. rolecrawl goes on trying |
| "A card is on no column" | Its status is none of the board's | Give it the status that the alert suggests |
| "A note could not be finished" | It was cut off as it was written, and has changed since | Copy what is missing from its file in `backups/unfinished-notes/` |

[When each alert is sent](development/board-and-watcher.md#when-each-alert-is-sent) has the rare cases. When you start a run or a draft in a terminal and see it end there, you get no alert about it.

<a id="being-told-when-the-runs-stop"></a>
<a id="if-the-computer-itself-is-off"></a>

## 💓 If the computer itself is off

rolecrawl cannot tell you then, and a monitoring service can:

1. Make a check at a service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/), which expects a message as often as your `run_days` and `run_times` say.
2. Set `heartbeat_url` in `config.toml` to the check's address.

rolecrawl fetches that address after each run that finishes, and the address with `/fail` after a scheduled run that stops. When neither comes, the service tells you. To see that it works, look at the service's page after the next run.

You can also look yourself: `rolecrawl status` and `Status.md` say when the last run was, and whether one was missed.

---

[All guides](README.md)
