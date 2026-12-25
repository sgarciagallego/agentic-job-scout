<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · 4 minutes to read

# Alerts

rolecrawl tells you once about each thing to do or to decide. That is a run that stopped, new roles, or a draft that failed or is ready to read. Reading an advert never sends an alert by itself. [Alerts](reference.md#alerts) in Reference lists what triggers one. This page is how to receive them.

<a id="being-told-when-something-needs-you"></a>

## 🔔 Being told when something needs you

Set `notify_url` in `config.toml` to a web address that accepts messages. It is sent one JSON message for each alert: `{"title": "...", "message": "...", "text": "title: message"}`. A run you start yourself, with its messages on a terminal, shows how it ends on screen and sends nothing there.

Each alert fits a lock screen. Its title says what happened. Its message gives the reason in a few words, then one thing to do. When there is nothing to do, it says that rolecrawl goes on by itself. The whole reason is in the place that the message names, or in `Status.md`.

When a run adds roles, the title says how many, and how many are rated High. When you move several cards into To draft together, you hear once, after the last draft is written.

Work that stays stuck ends in an alert too, never only in a line of a log. You get one alert naming the role, and rolecrawl keeps trying. Two examples:

- After 2 hours, a role's folder that Windows refuses to move to `Archive/`.
- After 10 minutes, new research that a role's notes cannot take, as another program has one open or the disk is full.

| Service | Set `notify_url` to | Notes |
|---|---|---|
| [ntfy](https://docs.ntfy.sh/publish/) | `https://ntfy.sh/your-topic?tpl=yes&t={{.title}}&m={{.message}}` | The template turns the JSON into a title and a message. Pick a topic name nobody could guess, or use your own ntfy server |
| Home Assistant | `http://your-server:8123/api/webhook/a-long-random-string` | With the automation below |
| A chat webhook in the Slack style | The webhook's address | It reads `text` |

To see that it works, send the same message yourself, from a terminal on Linux or macOS. Put your own address in the last line:

```sh
curl -g -H "Content-Type: application/json" \
  -d '{"title": "rolecrawl test", "message": "It works", "text": "rolecrawl test: It works"}' \
  "<your notify_url>"
```

`-g` lets the address hold braces, as the ntfy one does. The message should reach your phone or chat within a few seconds. An alert that cannot be sent is logged, and never stops a run.

For Home Assistant, use an automation with a webhook trigger and a notify action. Put your own webhook ID and your phone's action in it:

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

Find your phone's notify action under Developer tools, Actions: it's named after the device, and a wrong name fails without a notification. Home Assistant's automation format changes between versions, so build the automation in its editor if this fails to load as written. The webhook's ID is the only secret, so make it long.

<a id="choose-what-you-hear-about"></a>

## 📣 Choose what you hear about

Every kind of alert is on until you say otherwise. To hear about fewer, list the ones you want in `config.toml`, then restart the watcher:

```toml
notify_about = ["problems", "drafts"]  # nothing about new roles
```

[Configuration](configuration.md#housekeeping) says what each kind is. The list holds for `notify_url` and for the desktop.

An alert about one draft, card or note names the role on a lock screen, and one about new roles or several drafts never does.

<a id="desktop-alerts"></a>

## 💻 Desktop alerts

On a computer, each alert is also shown as a desktop notification. The one about new roles comes at the end of each run there, also when there are none. It says too how many roles you track have closed, and what went wrong.

| System | How it is shown | What you need |
|---|---|---|
| Linux | `notify-send`, with rolecrawl's mark: a white heron on an orange square | `libnotify`, which most desktops have. Without it, nothing is shown. The mark is checked on KDE Plasma only: not yet on GNOME or another desktop |
| macOS | `osascript`, which every Mac has | Nothing. Not yet checked on a real Mac: which app's name the banner shows, and whether macOS asks first |
| Windows | Not shown | Set `notify_url` to be told: the ntfy recipe above works on a phone or a desktop |

On Linux, a scheduled run that was killed, or that could not start, has its alert from systemd. That unit file holds the full address of the mark. If the alert shows no mark, run `./rolecrawl schedule` again, as you do [after moving rolecrawl's folder](operations.md#running-it).

A notification program that fails to start, or takes over 10 seconds, is logged by the alert's title. A notification never stops a run. On a server, or in the container, there is no desktop: use `notify_url`.

<a id="being-told-when-the-runs-stop"></a>

## 💓 Being told when the runs stop

rolecrawl can only send an alert while it is running. The runs themselves can stop too: the computer or server is off, or the container is gone. A monitoring service notices that for you:

1. Create a check at a service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/). Set how often it should expect a message to match your `run_days` and `run_times`.
2. Set `heartbeat_url` in `config.toml` to the check's address.

rolecrawl fetches the address after each run that finishes, and the same address with `/fail` added after a scheduled run that stops. When neither comes, the service tells you. After the next run, the service's page shows the message it received.

If you look yourself, `./rolecrawl status` and `Status.md`, beside the tracker, say when the last run was and whether one was missed.

---

**Next:** [Fixing problems](troubleshooting.md) · [All guides](README.md)
