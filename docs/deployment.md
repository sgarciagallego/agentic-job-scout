<!-- Diátaxis: how-to -->
[Guides](README.md) › [On a server](README.md#on-a-server) · 6 minutes to read

# Running on a server

Run rolecrawl on a machine that is always on, so that the daily run and the board keep going while your computer sleeps. It can be a rented server, a home server or an old laptop. For setup on your own computer, see [Installing rolecrawl](install.md).

One container does both jobs: it starts the runs, and acts when you move a card. Run each `docker compose` command on this page in the folder that has `compose.yaml`.

<a id="what-you-need"></a>

## 📦 What you need

- **Docker with Compose,** or [Podman](development/container.md#podman), which needs one more file.
- **Room on the disk:** about 1.1 GB, or 1.4 GB with Claude Code.
- **Your AI assistant:** a key for [any of them](choosing-an-ai.md), a Claude plan, or a model of your own. A ChatGPT plan does not work here.
- **Your vault as plain files on the server.** [How it gets there](server-extras.md#your-vault-on-the-server) depends on what you sync with.

If you use rolecrawl on your own computer already, follow [Move from your own computer](server-extras.md#move-from-your-own-computer) instead of steps 3 to 5 below.

<a id="quick-start"></a>

## 🚀 Quick start

### Set it up

1. Make a folder for your settings and data, with the code beside them:

   ```sh
   mkdir ~/rolecrawl && cd ~/rolecrawl
   git clone https://github.com/sgarciagallego/rolecrawl.git src
   cp src/deploy/compose.yaml .
   cp src/deploy/.env.example .env && chmod 600 .env
   mkdir -p config profile data documents
   ```

2. Fill in `.env`: your vault's folder, your [time zone](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones), such as `America/New_York`, and [your AI](#the-ai-on-a-server).
3. To start from your CV, put the file in `profile/`. Setup asks for its name.
4. Build the image, and answer the questions. In them, your notes are in `/vault`, and your evidence and master CV in `/profile`:

   ```sh
   docker compose build
   docker compose run --rm rolecrawl init
   ```

   To download an image in place of building one, set `ROLECRAWL_IMAGE` in `.env`, and run `docker compose pull`.
5. [Fill in your evidence and master CV](evidence-and-master-cv.md), which are now in `profile/`.
6. Try it on ten adverts:

   ```sh
   docker compose run --rm rolecrawl run --no-discover --limit 10
   ```

### Start it

```sh
docker compose up -d
```

**If one of today's `run_times` has passed, a full run starts at once.** The first is the largest: about 110 calls to the AI, then up to 40 minutes of looking for companies. With a key, [they cost money](choosing-an-ai.md#choose-in-a-minute).

To wait, start it after midnight, or set `run_times` to a time still to come. For a smaller first run, set `max_reviews_per_run` lower.

<a id="check-that-it-works"></a>

## ✅ Check that it works

Run `docker compose ps`. It says `healthy` once the watcher has looked at the board. Then move a card into **To draft**, and it goes through **Drafting** to **Ready to apply**.

**If it says `unhealthy`,** a note cannot be read, the disk is full, or the vault is away or cannot be written to. `docker compose logs` says which. Mend that, and it is `healthy` again within two minutes.

**If your vault is on a drive that you connected later,** run `docker compose restart rolecrawl`, as the container [cannot see it](https://docs.docker.com/engine/storage/bind-mounts/#configure-bind-propagation) until then.

To watch it work, run `docker compose logs -f`, whose lines are also kept in `data/state/rolecrawl/logs/`.

<a id="folders"></a>

## 📁 Folders

| Beside `compose.yaml` | In the container | Holds |
|---|---|---|
| `config/rolecrawl/` | `/config/rolecrawl/` | `config.toml`, and `secrets.toml` if you use one |
| `profile/` | `/profile/` | Your evidence, master CV and fonts |
| `data/` | `/data/` | Everything rolecrawl saves |
| `documents/` | `/documents/` | Drafts, if you [keep them there](server-extras.md#keep-your-documents-on-the-server) |
| `VAULT_DIR` in `.env` | `/vault/` | Your notes |

**Back up** all of them, with `.env` and `compose.yaml`. Sync is no backup, as a deletion syncs too. `.env` and `secrets.toml` hold secrets, so keep that copy private.

<a id="cannot-be-written-to"></a>

### When a folder cannot be written to

All five folders must belong to the user that the container runs as. That is 1000, unless you built the image with another `PUID` and `PGID` in `.env`. `ls -ln` shows the number of each folder's owner.

Give them to the right one with this, and do the same for the vault:

```sh
sudo chown -R <user ID>:<group ID> config profile data documents
```

- **To use your own number,** which `id` shows, set `PUID` and `PGID` to it and build the image. A published image always runs as 1000.
- **With Podman without root,** leave the owner as it is, and use [the file for Podman](development/container.md#podman).

<a id="settings-on-a-server"></a>

## 🔧 Settings on a server

| Setting | Value |
|---|---|
| `vault` | `"/vault"` |
| `evidence_file`, `master_cv`, `writing_guides`, `prose_check` | Paths under `/profile/`, or under `/vault/` to edit them from any device |
| `monthly_budget` | With a key, a number of dollars, such as `20`. 0 means no limit |
| `secrets_file` | `"/config/rolecrawl/secrets.toml"`, if you use one |

A change to `config.toml` counts a few seconds after you save it. After a change to `.env`, run `docker compose up -d`, as a restart [does not read it](https://docs.docker.com/reference/cli/docker/compose/restart/).

<a id="claude-on-a-server"></a>
<a id="the-ai-on-a-server"></a>

## 🤖 The AI on a server

| You have | In `config.toml` | In `.env` |
|---|---|---|
| A key | `ai_provider`, with [your AI's name](ais.md), such as `"openai"` | The key, such as `OPENAI_API_KEY=...` |
| A Claude plan | `ai_provider = "claude-code"` | `CLAUDE_CODE_OAUTH_TOKEN=...` and `CLAUDE_CODE=1` |
| A model of your own | `ai_provider`, `review_model` and `ai_url` ([the steps](choosing-an-ai.md#use-a-model-on-your-own-computer)) | Its key, if it has one |

For a model of your own, give the address of its computer: `localhost` would be the container itself. That computer has to [answer others](ais.md#on-your-own-computer).

When the AI cannot be reached, or a limit is used up, cards wait in **To draft** and you get one alert.

<a id="with-a-claude-plan"></a>

### With a Claude plan

1. On a computer where you are signed in to Claude Code, run `claude setup-token`. The token lasts a year.
2. Put it in `.env`, as in the table.
3. Run `docker compose build`, or use the published image whose tag ends in `-claude-code`.

The work counts towards your plan's limits, which [assume ordinary, individual use](https://code.claude.com/docs/en/legal-and-compliance). A daily run and some drafts are within that, but for several runs a day, use a key.

<a id="pause-the-daily-runs"></a>

## 💤 Pause the daily runs

This stops the runs, and you can still move cards.

1. In `compose.yaml`, add the last line here:

   ```yaml
   services:
     rolecrawl:
       command: ["watch"]
   ```

2. Run `docker compose up -d`. A run in progress is cut off.
3. A minute later, check that this says "Scheduled runs are paused":

   ```sh
   docker compose exec rolecrawl rolecrawl schedule --show
   ```

To do one run meanwhile, use `docker compose exec rolecrawl rolecrawl run`. To stop everything, cards included, run `docker compose stop`.

To resume, take the line out and run `docker compose up -d`. If one of today's `run_times` has passed, a run starts at once.

<a id="updating"></a>

## 🔄 Updating

Read the [release notes](../CHANGELOG.md) first. Then, beside `compose.yaml`:

```sh
git -C src pull
docker compose build
docker compose up -d
```

With a published image, run `docker compose pull` in place of the second line.

- **When the board changes,** such as its columns or colours, run `docker compose exec rolecrawl rolecrawl tracker`.
- **For a new major version,** such as 6.0.0, run `docker compose stop` before the last line, then `docker compose run --rm rolecrawl init`. It shows what it will change, and asks.
- **To go back,** change your settings and cards [as an older version needs](upgrading.md#go-back-to-an-older-version) first.

You can also [update from a script](server-extras.md#update-from-a-script).

<a id="more-for-a-server"></a>

## 🧰 More for a server

| To | Read |
|---|---|
| <a id="moving-from-your-own-computer"></a>Move here from your own computer | [Move from your own computer](server-extras.md#move-from-your-own-computer) |
| <a id="the-vault"></a>Get your vault onto the server | [Your vault on the server](server-extras.md#your-vault-on-the-server) |
| <a id="documents"></a>Open your CVs and letters in a browser | [Keep your documents on the server](server-extras.md#keep-your-documents-on-the-server) |
| <a id="spend"></a>Limit the cost, or estimate it | [What it costs](server-extras.md#what-it-costs) |
| <a id="adding-an-advert-by-hand"></a>Add an advert from the server | [Add an advert](server-extras.md#add-an-advert) |
| <a id="alerts"></a>Be told of new roles and problems | [Alerts](alerts.md) |
| <a id="podman"></a>Use Podman | [Podman](development/container.md#podman) |
| <a id="licences-in-the-image"></a>See the licences | [Licences in the image](development/container.md#licences-in-the-image) |

---

[All guides](README.md)
