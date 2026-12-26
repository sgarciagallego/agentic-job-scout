<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · 6 minutes to read

# Upgrading

Get the new version, run the setup again, and start the schedule again. Your settings and your notes stay, and the setup asks before it changes any of them.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="upgrade"></a>

## 🔄 Upgrade

1. Get the new version:

   | Installed | Run |
   |---|---|
   | With uv | `uv tool upgrade rolecrawl` |
   | With pipx | `pipx upgrade rolecrawl` |
   | In a clone | `git pull` |
   | On a server | Follow [Updating](deployment.md#updating) instead of these steps |

2. Run the setup, which asks only about what is new:

   ```sh
   ./rolecrawl init
   ```

3. Start the schedule on the new version:

   ```sh
   ./rolecrawl schedule
   ```

When the first number of the version goes up, as from 4.x to 5.0.0, read the [release notes](../CHANGELOG.md) first. Other commands then stop until `init` has done its part.

### When `git pull` stops

If it says "Need to specify how to reconcile divergent branches", the history on GitHub was rewritten. With no changes of your own in the clone, move it to the new history:

```sh
git fetch origin
git reset --keep origin/main
```

<a id="what-the-setup-may-ask"></a>

## 💬 What the setup may ask

Each question is about something older or missing. If you say no, nothing changes. Views and notes are copied first, to `backups/` in your data folder or to the bin.

| It asks | A yes gives you | Our advice |
|---|---|---|
| "Change the labels?" | Newer labels on views you changed before 5.2.0. Your changes stay | Yes |
| "Rewrite the tracker views?" | The board and tables as they are now | Yes, unless [you changed yours](#get-the-newer-tracker-views) |
| "Write it?" | The board, when there is none | Yes |
| "Add that note?" | `Status values.md`, so that Obsidian offers every status | Yes. First, make [`status` text](vault-sync.md#a-device-that-gets-no-obsidian-folder) on a device without `.obsidian` |
| "Write this version's colours?" | Today's colours, if you never changed them | Yes |
| "Take those titles out?" | Notes from before 5.1.0 without their title | As you like |
| "Change them now?" | [Clearer properties](#give-older-notes-the-clearer-properties) in older notes | Yes, once your vault has synced |
| "Have the AI write them again now?" | Older roles in [the newer format](older-roles.md) | Yes |
| "Move them now?" | Earlier drafts in [the bin](undo.md#the-bin), for 30 days. Those of a role you applied for are kept | Yes |


### Get the newer tracker views

An update can change what the board and the tables show, and yours stay as they are until you say yes.

1. Run `./rolecrawl init`. On a server, run `docker compose run --rm rolecrawl init`.
2. Say yes to "Rewrite the tracker views?". The lines above it say which views you have, and what goes.
3. Close the tracker in Obsidian, and open it again.

It worked when the Open roles view has a **Status (edit)** column.

**Say no if you changed your views,** or if you work from the Follow up view, as both would go. To add only the field for your reason, choose `motivation` in the view's **Properties** menu.

`./rolecrawl tracker` writes the views too, but without asking and without a copy.

### Give older notes the clearer properties

`why_not` becomes `dealbreaker`, with what you wrote there. rolecrawl's own tag goes, such as `job-role`, and so does `depth` in `Company`.

> [!WARNING]
> Wait until your vault has synced before you say yes. On a device that is behind, a card can look as if you had just moved it back. Its CV and letter then go to [the bin](undo.md#the-bin), for 30 days.

If a search, a template or a base file of your own names `why_not` or the tag, change it there too. [What `init` moves and changes](development/board-and-watcher.md#what-init-moves-and-changes) has every case.

<a id="rename-the-board"></a>

### Rename the board

A tracker made before 5.1.0 is called `Job search tracker.base`, and works as well under that name. To give it the new one, rename it to `Tracker` in Obsidian's file explorer, and say yes if it asks to update links.

A rename in your file manager would break those links. Afterwards, let your other devices sync.

`Calibration.md` is no longer written, so delete yours when you have kept what you added to it.

<a id="go-back-to-an-older-version"></a>

## 🔙 Go back to an older version

An older version stops on a setting that it does not know, so it needs your older `config.toml` too. The oldest that works on macOS and Windows is 5.0.0.

1. Stop it with `./rolecrawl schedule --off`. On a server, run `docker compose stop`.
2. Keep a copy of `config.toml`. If the folder has a `config.toml.<date>-<time>.bak` from just before you upgraded, put that in its place.
3. Do what [the table below](#what-an-older-version-does-not-know) says for that version.
4. Get the version, such as 5.13.0:

   | Installed | Run |
   |---|---|
   | With uv | `uv tool install rolecrawl==5.13.0` |
   | With pipx | `pipx install --force rolecrawl==5.13.0` |
   | In a clone | `git checkout v5.13.0` |
   | On a server | Set `ROLECRAWL_IMAGE` in `.env` to that version's image, then run `docker compose pull` |

5. Run `./rolecrawl tracker`, or `docker compose run --rm rolecrawl tracker`, for the views of that version. If it says "not a setting", delete that line and run it again.
6. Start it with `./rolecrawl schedule`, or `docker compose up -d`.

### What an older version does not know

| Going back to | Do this first |
|---|---|
| 5.16.4 or earlier | Put back [the older notes](older-roles.md#put-the-older-notes-back) of roles to draft. The bin keeps them 30 days |
| 5.14.0 or earlier | It works with Claude alone. In place of `ai_provider = "anthropic"`, write `claude_backend = "api"` |
| Before 5.12.0 | Nothing. It leaves out reasons typed under `dealbreaker` |
| Before 5.1.0 | Rename `Tracker.base` to `Job search tracker.base` in Obsidian, or you get two trackers |
| 4.x | Move each card out of To draft, and later into Generate. Or [use your older notes](#put-back-the-older-roles-folder) |
| Before 4.4.0 | Nothing. It ignores cards in To add |

- **With uv,** add `--with 'anthropic>=2'` if your AI is `anthropic`. PyPI starts at 4.3.1.
- **On a server,** the image is `ghcr.io/sgarciagallego/rolecrawl:5.13.0`, with `-claude-code` added for a Claude plan.
- **On a server that builds its own image,** run `git -C src checkout v5.13.0`, then `docker compose build`.

To upgrade again: `uv tool install rolecrawl@latest`, `git switch main` in a clone, or the newer image. On a server that builds its own, run `git -C src switch main`. Then follow [Upgrade](#upgrade).

<a id="upgrading-from-an-older-version"></a>
<a id="from-before-version-5"></a>

## ⏳ From before version 5

`./rolecrawl init` moves what older versions kept elsewhere: settings in `config.json`, data in the project's folder, folders called `agentic-job-scout`, and older notes. It shows what it will do, and asks. A file that it would write over stays where it is, for you to sort out.

From 4.x, stop the schedule with `./rolecrawl schedule --off` before you upgrade, as an older watcher could undo what `init` does. Notes in the older one-file layout can also be moved with `./rolecrawl migrate --apply`.

Four things are different in 5.0.0:

- **The Generate column is called To draft.** `init` renames it in your notes.
- **Claude Code gets no API key from rolecrawl.** Sign in with `claude`, or [use Claude with a key](ais.md#use-claude-with-a-key).
- **Messages go to stderr.** A script that reads them from stdout needs `2>&1`.
- **`./rolecrawl claims` is gone.** Type `./rolecrawl check --claims "<Company>"`.

<a id="put-back-the-older-roles-folder"></a>

### Put back the notes from before 5.0.0

Do this only when you go back to 4.x, and after you have stopped the schedule. With a newer watcher running, each card in Generate would be drafted.

Before `init` renames Generate, it copies `Roles` to `backups/rename-statuses-<date>-<time>/` in your data folder. Putting that copy back loses every role and change since then, and later runs skip those adverts as already seen.

1. Move `Roles` out of the vault, and keep it. Unless you set `documents_dir`, it has your drafts too.
2. Copy `Roles` from the backup into its place.
3. Move any card in Generate that you do not want drafted.
4. Delete the roles that you archived since then, as each is in `Archive/` too.

---

[All guides](README.md)
