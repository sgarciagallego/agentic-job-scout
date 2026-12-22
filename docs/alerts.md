<!-- Diátaxis: how-to -->
# Alerts

rolecrawl tells you once when something needs you, and never once for each advert or card. [Alerts](reference.md#alerts) in Reference lists what triggers one. This page is how to receive them.

## Being told when something needs you

`notify_url` is sent one JSON message when something needs you: `{"title": "...", "message": "...", "text": "title: message"}`. What that covers is listed under [Alerts](reference.md#alerts). A run you start yourself, with its messages on a terminal, shows its stop on screen and sends no alert.

| Service | Set `notify_url` to | Notes |
|---|---|---|
| [ntfy](https://docs.ntfy.sh/publish/) | `https://ntfy.sh/your-topic?tpl=yes&t={{.title}}&m={{.message}}` | The template turns the JSON into a title and a message. Pick a topic name nobody could guess, or use your own ntfy server |
| Home Assistant | `http://your-server:8123/api/webhook/a-long-random-string` | With the automation below |
| A chat webhook in the Slack style | The webhook's address | It reads `text` |

A Home Assistant automation with a webhook trigger and a notify action:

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

## Desktop alerts

On a computer, each alert is also shown as a desktop notification, and so is the summary at the end of a run.

| System | How it is shown | What you need |
|---|---|---|
| Linux | `notify-send` | `libnotify`, which most desktops have. Without it, nothing is shown |
| macOS | `osascript`, which every Mac has | Nothing. Which app's name the banner shows, and whether macOS asks first, is not yet checked on a real Mac |
| Windows | Not shown | Set `notify_url` to be told: the ntfy recipe above works on a phone or a desktop |

A notification program that fails to start, or takes over 10 seconds, is logged by the alert's title. Either way, a notification never stops a run. On a server, or in the container, there is no desktop: use `notify_url`.

## Being told when the runs stop

An alert can only tell you about a failure that rolecrawl is running to notice. The runs themselves can stop too: the server is off, or the container is gone. For that, set `heartbeat_url` to a check at a monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/). It expects a fetch after each run, and tells you when one fails to come. `Status.md`, beside the tracker, shows the same thing if you look.
