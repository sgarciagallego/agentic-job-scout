# Running on a server

For setup on your own computer, see the [README](../README.md). This page is for a machine that is always on, so the daily run and the board don't depend on your computer being awake.

On a server, one container does both jobs: `rolecrawl watch --runs` starts the daily run at `run_times` and acts when you move a card. It uses the Anthropic API, so it needs no Claude Code login.

## What you need

| Thing | Why |
|---|---|
| Docker with Compose | The image carries Python, the Anthropic SDK, Chromium (for PDFs), poppler and Node |
| An Anthropic API key | `claude_backend = "api"`. See [Spend](#spend) before the first run |
| Your vault as real files on the server | rolecrawl reads and writes Markdown files. See [The vault](#the-vault) |
| Your profile files | `Evidence.md`, your master CV with its fonts, and your writing guides |

## Folders

Keep everything for the deployment in one folder, such as `~/docker/rolecrawl/`:

| Folder on the server | In the container | Holds |
|---|---|---|
| `config/rolecrawl/` | `/config/rolecrawl/` | `config.toml`, and `secrets.toml` if you use one |
| `profile/` | `/profile/` (read-only) | `Evidence.md`, the master CV and its `fonts/`, your writing guides, `prose-check.mjs` |
| `data/` | `/data/` | Everything rolecrawl saves: boards, verdicts, seen adverts, spend, logs. Back this up |
| your vault's folder | `/vault/` | The notes |
| `.env` | environment | `ANTHROPIC_API_KEY=...`, readable by you alone (`chmod 600`) |

## The compose file

```yaml
services:
  rolecrawl:
    build:
      context: ./src # a clone of this repository
    image: rolecrawl:local
    container_name: rolecrawl
    restart: unless-stopped
    env_file: .env
    environment:
      - TZ=Europe/London # run_times are read in this time zone
    volumes:
      - ./config:/config
      - ./profile:/profile:ro
      - ./data:/data
      - /path/to/your/vault:/vault
    extra_hosts:
      - host.docker.internal:host-gateway # only if notify_url points at this server
```

The container runs as user 1000. If the owner of the vault's folder has another ID, build with `--build-arg UID=... --build-arg GID=...`, or the notes it writes won't be yours.

## Settings that differ on a server

Copy your `config.toml` across, then change these:

| Setting | Value on the server |
|---|---|
| `claude_backend` | `"api"` |
| `review_model`, `research_model`, `draft_model` | Full model IDs or the short names, as before |
| `monthly_budget` | A number of dollars. Don't leave it at 0 |
| `vault` | `"/vault"` |
| `evidence_file`, `master_cv` | Paths under `/profile/` |
| `writing_guides`, `prose_check` | Paths under `/profile/` |
| `secrets_file` | `"/config/rolecrawl/secrets.toml"`, if you use one |
| `documents_dir` | `""`, so drafts are saved in each role's folder in the vault and reach your other devices |
| `notify_url` | See [Alerts](#alerts) |

`run_days` and `run_times` are read by the watcher itself. `./rolecrawl schedule` isn't used in a container.

## First start

1. Check the settings without starting anything: `docker compose run --rm rolecrawl init --defaults`. It lists what's missing.
2. Try the pipeline on ten adverts: `docker compose run --rm rolecrawl run --no-discover --limit 10`.
3. Start it: `docker compose up -d`. `docker compose logs -f` shows each look that does something.
4. Move one card to Generate in Obsidian and watch it go through Drafting to Ready to apply.

## Moving from your own computer

Do these in order, so no advert is reviewed twice and two machines never write to the vault at once:

1. On your computer, stop the schedule: `./rolecrawl schedule --off`.
2. Copy `~/.local/share/rolecrawl/` to `data/share/rolecrawl/` on the server, and `~/.local/state/rolecrawl/` to `data/state/rolecrawl/`. These hold the boards your runs found and every advert already seen.
3. If you kept drafts in `documents_dir`, copy each role's files into its folder in the vault.
4. Start the container and check the next scheduled run in `Status.md`, beside the tracker.

Keep the old schedule off. To go back, stop the container before turning it on again.

## The vault

rolecrawl needs the vault as a folder of Markdown files on the server. How it gets there depends on how you sync:

| You sync with | On the server |
|---|---|
| Syncthing, a network share, or git | Point the `/vault` mount at the synced folder |
| Obsidian Sync | Obsidian's headless client keeps a folder in step ([obsidian.md/help/sync/headless](https://obsidian.md/help/sync/headless)) |
| Self-hosted LiveSync | The notes are in CouchDB as chunks, not files, so something must mirror them to a folder. See below |

### Self-hosted LiveSync

The plugin's author publishes a command-line client built from the same code, with a `daemon` command that keeps a folder and the database in step in both directions ([its README](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md)). Run it as its own container, sharing the vault's folder with rolecrawl. Don't read or write the CouchDB documents directly: the format is not a stable interface, and with encryption on it can't be written by hand.

A second writer on your vault can damage every device at once, because deletions sync too. The client is young and has had bugs that deleted files. Before pointing it at your real database:

1. Back up: replicate the database to a second one in CouchDB, and keep a copy of the vault's folder from a device.
2. Point the client at the copy, not the original, and at an empty folder.
3. Check each of these against the copy:

   | Check | Why |
   |---|---|
   | Your setup URI works with your encryption and path obfuscation settings | It shares the plugin's code, but confirm it |
   | A note edited on your phone changes on the server, and how long it takes | This is the delay before a moved card is seen |
   | A new folder with several files written at once reaches Obsidian | rolecrawl creates a folder per role; an earlier version missed files in new folders |
   | Files arrive with their contents, not empty | An open issue reports empty files |
   | Restarting the client several times deletes nothing | An earlier version marked present files as deleted at start-up |
   | A note edited on two sides at once | See which side wins and whether a conflict is reported |

   Three things that showed up when this was set up for real:

   - **A container may not reach your public sync address.** Point the client at CouchDB's own address on the Docker network instead (`http://couchdb:5984`), with `remote-set`.
   - **A copy made by CouchDB replication won't decrypt** until you also copy the `_local/obsidian_livesync_sync_parameters` document, which replication leaves behind. It holds the encryption salt.
   - **The real database refuses a new device at first** ("The remote database is locked and this device is not yet accepted"). That is LiveSync's normal handling of an unknown device. Run `fetch --force --write-settings` into an empty folder, then start the daemon.

4. Pin the image to a version close to your plugin's. Don't use `latest`, and don't restart it automatically without limit: its start-up check stops when many files look missing, and a restart loop would get past that.
5. Limit it to the tracker's folder if its ignore file allows, so a fault can't reach the rest of your vault.

rolecrawl is written to sit beside a sync tool: it waits until a note has been still for three seconds, writes each new note once, changes one property at a time, and never rewrites what you've typed.

## Documents

There are two places a drafted CV and cover letter can live on a server:

| Where | Setting | Reach them by | Suits |
|---|---|---|---|
| The role's folder in the vault | `documents_dir = ""` | Your sync tool, on every device | Reading PDFs offline in Obsidian. A copy sits on each device, and Obsidian can't display the HTML |
| A folder on the server, outside the vault | `documents_dir` and `documents_url` | A browser, over your home network or VPN | One copy, on the server. PDF and HTML both open in any browser |

For the second, mount a folder into the container as `/documents`, set `documents_dir = "/documents"`, and serve the same folder read-only with a small web server. Set `documents_url` to its address, and each role's `Application` note links there.

```yaml
  documents:
    image: nginx:1.29-alpine # pin a version
    container_name: rolecrawl-documents
    restart: unless-stopped
    ports:
      - "8085:80" # reachable on your home network and VPN only: don't forward it from your router
    volumes:
      - /path/to/documents:/usr/share/nginx/html:ro
      - ./documents.conf:/etc/nginx/conf.d/default.conf:ro
```

`documents.conf` turns on a plain listing and nothing else:

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    charset utf-8;
    autoindex on;
    add_header X-Robots-Tag "noindex, nofollow" always;
}
```

A CV carries your address and phone number, so keep this behind your VPN and off the public internet. Anyone on your home network can open it; put it behind your reverse proxy with an access list if that matters.

To edit a draft, open the folder from your computer over SFTP (most file managers and editors can) or an SSH remote editor, change the HTML and save. The watcher prints the PDF again and checks it.

## Spend

| Layer | What it does |
|---|---|
| No payment method on the Console account | When the credit runs out, requests stop. Nothing is charged |
| A monthly spend limit on the key's workspace, in the Console | Stops everything using that key |
| `monthly_budget` in `config.toml` | rolecrawl adds up its own calls and stops at this figure |

Use all three. `Status.md` shows the month's total after each run. A typical month of one daily run and thirty drafts on a mid-priced model costs tens of dollars, and the caps in `config.toml` (`max_reviews_per_run`, `max_research_per_run`) allow several times that, so the limits matter.

If your Claude plan includes monthly API credit, claim it in your Claude account's billing settings and make the key in the Console organisation it's linked to.

## Alerts

`notify_url` is sent one JSON message when something needs you: `{"title": "...", "message": "...", "text": "title: message"}`. What that covers is listed under [Alerts](how-it-works.md#alerts-notifypy).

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

An alert can only tell you about a failure that rolecrawl is running to notice. For the runs themselves stopping (the server is off, the container is gone), set `heartbeat_url` to a check at a monitoring service such as [Healthchecks.io](https://healthchecks.io/docs/http_api/): it expects a fetch after each run and tells you when one doesn't come. `Status.md`, beside the tracker, shows the same thing if you look.

## Updating

`git pull` in the clone, then `docker compose up -d --build`. Read the release notes first: a breaking change says what to run, and it's run the same way, with `docker compose run --rm rolecrawl init`.
