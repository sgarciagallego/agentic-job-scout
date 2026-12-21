<!-- Diátaxis: how-to -->
# Alerts

rolecrawl tells you once when something needs you, and never once for each advert or card. [How it works](how-it-works.md#alerts) lists what triggers an alert. This page is how to receive them.

## Being told when something needs you

`notify_url` is sent one JSON message when something needs you: `{"title": "...", "message": "...", "text": "title: message"}`. What that covers is listed under [Alerts](how-it-works.md#alerts).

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

Find your phone's notify action under Developer tools, Actions: it's named after the device, and a wrong name fails without a notification. Home Assistant's automation format changes between versions, so build the automation in its editor if this doesn't load as written. The webhook's ID is the only secret, so make it long.

## Being told when the runs stop

An alert can only tell you about a failure that rolecrawl is running to notice. For the runs themselves stopping (the server is off, the container is gone), set `heartbeat_url` to a check at a monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/): it expects a fetch after each run and tells you when one doesn't come. `Status.md`, beside the tracker, shows the same thing if you look.
