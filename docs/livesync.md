<!-- Diátaxis: how-to -->
[Guides](README.md) › [On a server](README.md#on-a-server) · 5 minutes to read

# Self-hosted LiveSync on a server

This Obsidian plugin keeps your notes in a CouchDB database, not in files. So a [server](deployment.md) also needs the plugin author's own [command-line client](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md), which keeps a folder and the database in step. On your own computer, you need nothing from this page.

> [!WARNING]
> A mistake here can delete notes on every device, as deletions sync too. Test on a copy of your database first, and [keep a backup](#1-back-up).

<a id="what-was-tested"></a>

## 🧪 What was tested

Version 1.0.57 of the client (`1.0.57-cli`) with CouchDB 3.5.3, between two clients, with encryption and path obfuscation on, under Podman.

Not tested, so check these yourself:

- The plugin itself, and a phone
- rolecrawl's own container and watcher beside the client
- The client's command `resolve`
- The last three steps of [the move](livesync-move.md#4-start-it)

<a id="what-you-run"></a>

## 📦 What you run

The client runs in a container of its own, beside rolecrawl's.

- **Two folders.** The vault, which rolecrawl shares, is `/vault` in it. One of its own, for its settings, is `/data`.
- **One user.** Give it [the user that rolecrawl runs as](deployment.md#folders). As root, which it is otherwise, it would write notes that rolecrawl cannot change.
- **One version.** Take one close to your plugin's, never `latest`.

In the commands here, replace what is in angle brackets. `<user>:<group>` are the numbers rolecrawl runs as, and `<network>` the Docker network that CouchDB is on. Podman without root also needs `--userns=keep-id`, and `--security-opt label=disable` on Fedora.

<a id="test-it-on-a-copy"></a>

## 🔬 Test it on a copy

### 1. Back up

Replicate the database to a second one in CouchDB, and copy the vault's folder from a device.

**Then copy one more document by hand,** before any client connects: `_local/obsidian_livesync_sync_parameters`. Replication leaves it out. A client that does not find it writes its own, and the copy can then never be decrypted.

### 2. Connect the client to the copy

1. Make a new, empty folder for the vault, and one for the client, for [the user that rolecrawl runs as](deployment.md#folders).
2. Make the client's settings, and answer with the passphrase of your setup URI:

   ```sh
   docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli init-settings /data/.livesync/settings.json
   docker run --rm -it -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli setup "<your setup URI>"
   docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-ls
   ```

3. Start nothing yet, as these settings name your **real** database. Give the ID that `remote-ls` listed the address of the copy:

   ```sh
   docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-set <id> 'sls+http://<user>:<password>@couchdb:5984/?db=<name of the copy>'
   ```

4. Run `remote-ls` again. Go on only if the database marked `active` is the copy.
5. [Fetch your notes](livesync-move.md#3-fetch-your-notes) into these folders.
6. [Start the client](livesync-move.md#4-start-it), by the first two steps there.

That address is CouchDB's own on the Docker network, as a container may not reach your public one. A plain `http://` fails. `remote-export <id>` prints it with your password, so never paste that anywhere public.

#### If a step there fails

**Never go back to part 2 of that page,** which is for the real database. If the client was started, run `docker stop livesync-client` and `docker rm livesync-client`. Then start again from step 1 here, with two new folders.

A note that is missing for one of the two reasons given there can stay missing in this test.

### 3. Check each of these

Everything here is on the copy. On your phone or computer, make a new vault for it, and never use your everyday one.

Do not use your setup URI there, as it names the real database. Type LiveSync's settings in by hand, with the name of the copy.

1. Stop rolecrawl, and copy its `data/` folder to `data-before-test/`. Otherwise, a later run skips the adverts of the test.
2. Set `VAULT_DIR` in `.env` to the test folder, and run `docker compose up -d`.
3. Go through [the checks](#the-checks).
4. When all of them pass, and [deletions are kept small](#keep-deletions-small), [move to your real database](livesync-move.md).

#### The checks

| Check that | Know that |
|---|---|
| A note that you edit on your phone reaches the server in about a second | It can take over a minute without `"liveSync": true` in the client's `.livesync/settings.json` |
| A new folder with several files reaches Obsidian | The client [can miss files](https://github.com/vrtmrz/obsidian-livesync/issues/1328) in a new folder |
| Your notes arrive with their text, not empty | [Empty files](https://github.com/vrtmrz/obsidian-livesync/issues/835) have been reported |
| Restarting the client several times deletes nothing | [Files deleted at start-up](https://github.com/vrtmrz/obsidian-livesync/issues/1143) have been reported |
| Two edits of one note at once, on different lines, both stay | On the same line, [neither wins](#a-note-that-stops-syncing) |

#### If a check fails

If you cannot mend it, do not go on:

1. Run `docker stop livesync-client` and `docker rm livesync-client`, and stop rolecrawl.
2. Delete an older `data-test/` if you have one. Then rename `data/` to `data-test/`, and `data-before-test/` to `data/`.
3. Put `VAULT_DIR` back as it was, and run `docker compose up -d`.

<a id="keep-deletions-small"></a>

### 4. Keep deletions small

The client refuses to start when more than ten files look missing, or a tenth of a large vault. Each restart checks again, and once fewer are missing, those are deleted on every device.

- **Limit how often it restarts by itself,** and stop it before you move or restore the vault.
- **Keep other folders out of its reach.** List each in a file `.livesync/ignore` in the vault, and restart the client.
- **Write each as `Folder/`.** Without the slash, its subfolders still sync.

Nothing protects a vault of ten files or fewer, nor files that are deleted while the client runs.

<a id="what-the-client-leaves-out"></a>

## 🙈 What the client leaves out

It never syncs hidden files, and `.obsidian` and [the bin](undo.md#the-bin) are hidden. So on each device, do the steps for [a device that gets no .obsidian folder](vault-sync.md#a-device-that-gets-no-obsidian-folder), for the statuses and the colours of the board.

<a id="a-note-that-stops-syncing"></a>

## 🚧 A note that stops syncing

When one line of a note changes on two sides at once, each side keeps its own, and the log says nothing. To look for that, stop the client, then ask about the note by its path in the vault:

```sh
docker run --rm -v <client folder>:/data -v <vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault info "<note>"
```

A conflict is under `conflictCandidates`. Save a copy of both texts, and keep one with `resolve "<note>" <revision>`, which nobody has tested here. Then start the client again.

<a id="restore-notes"></a>
<a id="restore-notes-beside-livesync"></a>

## 🛟 Restore notes

Look on another device first, and keep your backup until every note is back.

| What happened | What to do |
|---|---|
| It is missing on the server alone | Stop the client, put every file back, then start it |
| It is gone everywhere | Put it back on a device with Obsidian open, or on the server with the client running |
| You want an earlier version of one note | Put it back with the client running |

**Never put a note that is gone everywhere back while the client is stopped.** It would stay on the server alone. For many notes, try two or three first.

Afterwards, open one on another device. If its text is wrong or it is not there, paste the text from the backup in Obsidian.

---

**Next:** [Move LiveSync to your real database](livesync-move.md) · [All guides](README.md)
