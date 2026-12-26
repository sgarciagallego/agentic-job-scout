<!-- Diátaxis: how-to -->
[Guides](README.md) › [On a server](README.md#on-a-server) · 5 minutes to read

# More for a server

What you may want once rolecrawl [runs on a server](deployment.md), or just before. Take the part that you need, in any order.

Run each `docker compose` command in the folder that has `compose.yaml`, such as `~/rolecrawl`. `.env` is there too, and your settings are in `config/rolecrawl/config.toml`.

<a id="move-from-your-own-computer"></a>

## 🚚 Move from your own computer

In this order, no advert is reviewed twice, and two machines never write to your vault at once.

1. On your computer, stop the runs and the watcher, and keep them off: `rolecrawl schedule --off`.
2. On the server, do steps 1 and 2 of the [quick start](deployment.md#quick-start), and build the image.
3. Copy `config.toml` from `~/.config/rolecrawl/` to `config/rolecrawl/`, and change [the settings with a path](deployment.md#settings-on-a-server).
4. Copy your evidence, master CV and fonts from `Career` to `profile/`.
5. Copy what rolecrawl remembers, without `status.json`, which tells the two computers apart. On Windows, this and `config.toml` are [in other folders](files.md):

   | From your computer | To the server |
   |---|---|
   | `~/.local/share/rolecrawl/` | `data/share/rolecrawl/` |
   | `~/.local/state/rolecrawl/` | `data/state/rolecrawl/` |

6. Run `docker compose up -d`. The watcher waits until your vault has synced to the server.

If you had a `documents_dir`, copy the folders in it to [where drafts will live](#keep-your-documents-on-the-server). After the next run, `Status.md` shows it. To go back, stop the container before you turn the schedule on.

<a id="your-vault-on-the-server"></a>

## 📓 Your vault on the server

rolecrawl needs your notes as Markdown files in a folder, which `VAULT_DIR` in `.env` names.

| You sync with | On the server |
|---|---|
| Syncthing, a network share, or Git | Name the synced folder |
| Obsidian Sync | Run [its headless client](https://obsidian.md/help/sync/headless), which keeps a folder in step |
| Self-hosted LiveSync | Follow [Self-hosted LiveSync](livesync.md), as its notes are in a database, not in files |

<a id="keep-your-documents-on-the-server"></a>

## 📄 Keep your documents on the server

Your CVs and letters are in your vault, unless you choose a folder of the server for them:

| | In the vault | On the server |
|---|---|---|
| You open them | In Obsidian, offline too, but only the PDFs | In any browser, the PDFs and the HTML |
| Copies | One on each device | One, on the server |

### Set it up

Without step 2, only the server itself can open the page.

1. Set `documents_dir = "/documents"` in `config.toml`.
2. In `.env`, set `DOCUMENTS_BIND` to the server's address in your VPN, or to `0.0.0.0` on a server at home.
3. Start the small web server that shows them:

   ```sh
   docker compose --profile documents up -d
   ```

4. Set `documents_url` to its address, such as `http://your-server:8085`. Each role's `Application` note then links there. `DOCUMENTS_PORT` in `.env` changes the port.

> [!WARNING]
> A CV has your address and phone number, and the page asks for no password. On a rented server, never use `0.0.0.0`, which opens it to the whole internet. At home, never forward its port on your router.

[The bin](undo.md#the-bin) is there too. The page does not list it, but whoever types its address can open it. A proxy in front can ask for a password.

### Change a draft

Open the folder from your computer over SFTP, which most file managers can do. Edit the HTML and save it, and the watcher prints the PDF again and checks it.

<a id="add-an-advert"></a>

## ➕ Add an advert

The easiest way is [from the board](add-an-advert.md#from-the-board), on any device that has your vault. On the server itself, use a terminal:

```sh
docker compose exec rolecrawl rolecrawl add <link>
```

<a id="what-it-costs"></a>

## 💰 What it costs

Three limits keep the cost down, and each stops what the others miss:

| Limit | What it stops |
|---|---|
| One on the site of your AI's maker, where it has one | Everything that uses that key |
| `monthly_budget`, for an AI with a key | rolecrawl, at that many dollars a month |
| `max_calls_per_day`, for any AI | rolecrawl, after that many calls, until midnight |

`docker compose run --rm rolecrawl status` shows what this month has cost so far, and so does `Status.md`. [Choose in a minute](choosing-an-ai.md#choose-in-a-minute) has an estimate for each AI.

With a key for Claude, your plan may [include some credit each month](ais.md#use-claude-with-a-key).

<a id="estimate-it-with-your-own-settings"></a>

### Estimate it with your own settings

1. Set `monthly_budget`, to be safe if a guess is wrong.
2. Note what this month has cost, review ten adverts, and look again:

   ```sh
   docker compose run --rm rolecrawl status
   docker compose run --rm rolecrawl run --no-discover --limit 10
   docker compose run --rm rolecrawl status
   ```

3. Divide the difference by the adverts reviewed. That is what one costs, research included.
4. Multiply it by the adverts that pass your rules each day, which the run's note says, and by your runs in a month.
5. Draft one role, and look at the total again to see what a draft costs.

The first runs cost more, as every open advert is new to them.

<a id="update-from-a-script"></a>

## 🔄 Update from a script

`init` asks before it changes your notes. In a script, tell it to go ahead, and it still backs them up first:

```sh
docker compose stop
docker compose run --rm -T rolecrawl init --defaults --force
docker compose up -d
```

- **Older roles keep their headings,** also with `--force`, as that takes calls to the AI. To [move them](older-roles.md), run `docker compose run --rm rolecrawl init` in a terminal.
- **Without `--force`,** it changes no note, and still exits with code 0. If the update needed that change, the watcher waits and other commands stop.
- **An exit code of 1** means that the vault or its roles folder is missing, or cannot be written to. Mend that, and try again.
- **If you took the roles folder away yourself,** run `docker compose run --rm rolecrawl init` once in a terminal, and say yes.

---

[All guides](README.md)
