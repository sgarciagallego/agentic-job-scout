<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · Go to the part you need

# Syncing your vault

For running rolecrawl on a server, see [Running on a server](deployment.md). Most of this page is for one case: your vault syncs with the Obsidian plugin Self-hosted LiveSync. That plugin keeps your notes in a CouchDB database. So on the server your vault is a set of database documents, not the Markdown files rolecrawl reads and writes.

For iCloud Drive or OneDrive, see [the last section](#a-vault-in-icloud-drive-or-onedrive). Other sync tools keep plain files, and need nothing from this page unless yours leaves out the vault's `.obsidian` folder. Then [set the type of `status`](#a-device-that-gets-no-obsidian-folder) on each device. With [Syncthing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst), a card you move reaches the server a little late: by default it collects changes for 10 seconds before it sends them. A change it did not notice waits for the full scan, once an hour. A note changed on two devices at once leaves a second copy with `.sync-conflict-` in its name, which then syncs everywhere. Compare the two, keep what you need and delete the copy.

<a id="self-hosted-livesync"></a>

## 🔌 Self-hosted LiveSync

The plugin's author publishes a command-line client built from the same code. Its `daemon` command keeps a folder and the database in step in both directions ([the client's README](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md)). Run it as its own container, sharing the vault's folder with rolecrawl:

- Its README says how to [run it with Docker](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md#docker) and how to [set up an empty vault from a setup URI](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md#1-bootstrap-a-new-headless-vault). The setup URI is the address that carries your LiveSync settings.
- Give both containers the same user ID. The client's image names no user, so it runs as root, and rolecrawl could not change the notes it writes. Start it with `--user`, or `user:` in a Compose file, and the ID rolecrawl runs as ([Folders](deployment.md#folders)).
- Give it two folders: the vault, mounted at `/vault`, and one of its own for its database and settings, mounted at `/data`. Both must belong to that user.

Leave the CouchDB documents themselves alone: the format is not a stable interface, and with encryption on it cannot be written by hand.

**What is tested.** The steps work with version 1.0.57 of the client (the image tag `1.0.57-cli`) and CouchDB 3.5.3, with encryption and path obfuscation on. They are tested between two clients, under Podman. Not tested: the plugin itself, a phone, and the client's `resolve` command. Nor are rolecrawl's own container and watcher, the copy of `data/`, or the last two steps of [the move](#move-to-your-real-database). Your setup can behave differently, so step 3 has you check each point yourself.

> [!WARNING]
> A second writer on your vault can damage every device at once, because deletions sync too. People have reported faults in the client that [deleted files from the database at start-up](https://github.com/vrtmrz/obsidian-livesync/issues/1143).

Before pointing it at your real database:

1. Back up: replicate the database to a second one in CouchDB, and keep a copy of the vault's folder from a device.
2. Point the client at the copied database, not the original, and at an empty folder. Know these first:

   - **A copy made by CouchDB replication cannot be decrypted** until you also copy the `_local/obsidian_livesync_sync_parameters` document, which replication leaves behind. Copy it before any client connects: a client that finds none writes its own, and the copy can then never be decrypted. It holds [the salt the encryption uses](https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/datastructure.md).
   - **A container may not reach your public sync address.** Give the client CouchDB's own address on the Docker network instead, with `remote-set <id> 'sls+http://<user>:<password>@couchdb:5984/?db=<database>'`. The single quotes protect a `$` in the password. A plain `http://` address fails. `remote-ls` lists the IDs, and `remote-export <id>` prints the present address. That holds your CouchDB password, so never paste it anywhere public.
   - **A database can refuse a new device at first.** `daemon` then says "The remote database has been rebuilt or corrupted since we have synchronized last time". LiveSync does that for a device it does not know. Run `fetch --force --write-settings` with an empty folder, then start the daemon.

3. Before you start rolecrawl on the test folder, stop it and copy its `data/` folder to `data-before-test/`. What it reviews in the test is remembered in `data/`, so a later run would skip those adverts. Then check each of these against the copy:

   | Check | Why |
   |---|---|
   | Your setup URI works with your encryption and path obfuscation | It shares the plugin's code, but confirm it |
   | A note edited on your phone changes on the server, and how long it takes | This is the delay before a moved card is seen. A setup URI can leave `liveSync` off, and an edit can then take over a minute. With `"liveSync": true` in the client's `.livesync/settings.json`, it takes about a second. With `daemon --interval 20`, it takes up to about 20 seconds |
   | A new folder with several files written at once reaches Obsidian | rolecrawl creates a folder for each role. The client [can miss files written into a folder made a moment before](https://github.com/vrtmrz/obsidian-livesync/issues/1328) |
   | Files arrive with their contents, not empty | [Empty files have been reported](https://github.com/vrtmrz/obsidian-livesync/issues/835) |
   | Restarting the client several times deletes nothing | The client can take a file for deleted while it starts |
   | A note edited on two sides at once | Changes to different lines merge. Changes to the same line, such as `status:`, do not ([A note that stops syncing](#a-note-that-stops-syncing)) |

4. Name one version of the image, close to your plugin's, never `latest`.
5. Limit how often it restarts by itself. Its start-up check stops when more than ten files look missing, or more than a tenth of them in a large vault. A restart runs the check again, and it passes as soon as fewer are missing. The files still missing are then recorded as deleted, on every device. So stop the client before you restore or move the vault ([Restore notes](#restore-notes-beside-livesync)). The check does not protect a vault of ten files or fewer. Nor does it cover files deleted while the client runs: that has no limit.
6. Keep the rest of your vault out of its reach, if you can. A `.livesync/ignore` file in the vault's root lists what the client leaves alone, in both directions. It has no way to say "only this folder", so list the other folders one by one, each as `Folder/` or `Folder/**`. A bare `Folder`, or `Folder/*`, does not cover the notes in its subfolders. Restart the client after changing it.
7. When every check passes, [move to your real database](#move-to-your-real-database).

### Move to your real database

> [!WARNING]
> Never point the client you tested with at the real database. Its own database remembers the files of the copy. A file it remembers and cannot find counts as deleted, and that deletion reaches every device. So the real database gets a new client folder and a new vault folder, both empty.

Stop at the first step that fails. Until step 6 the client writes no note to your database.

1. Stop rolecrawl and the client, and leave both stopped. Check that neither is in the list `docker ps` prints.
2. Back up again, as in step 1 above, into a database with a new name. Copying into the first copy would mix the two. Check that the backup is whole before you go on:

   - **The database:** CouchDB shows the same `doc_count` for the copy as for the original, at `http://<couchdb address>/<database>`.
   - **The salt:** copy the `_local/obsidian_livesync_sync_parameters` document before any client connects to the copy. Then open it in both databases, at `http://<couchdb address>/<database>/_local/obsidian_livesync_sync_parameters`. `pbkdf2salt` must be the same in both, or the backup can never be decrypted.
   - **The vault's folder:** the copy has as many notes as the device, and a few of them open with their text.
3. Make two new, empty folders, one for the vault and one for the client. Keep the old ones until you have finished, and copy nothing from them but `.livesync/ignore`, if you use it. It goes in the new vault folder. Then list both:

   ```sh
   ls -lan <new vault folder> <new client folder>
   ```

   Nothing but `.livesync` may be in them. The line that ends in a single `.` shows each folder's owner, which must be the user and group rolecrawl runs as.
4. Create the client's settings from your setup URI. In each command here, replace the parts in angle brackets. `<network>` is the Docker network CouchDB is on, and `<user>:<group>` the IDs rolecrawl runs as. With rootless Podman, add `--userns=keep-id` to each `docker run`, and `--security-opt label=disable` where SELinux is on, as on Fedora.

   ```sh
   docker run --rm -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli init-settings /data/.livesync/settings.json
   docker run --rm -it -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli setup "<your setup URI>"
   docker run --rm -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-ls
   ```

   If the first says `Settings file already exists`, an earlier try made it: go on to `setup`. The second asks for the setup URI's passphrase. The third lists the database the client will use, marked `active`. Go on only if it names the real one, at an address the container can reach. If you change the address with `remote-set`, run `remote-ls` again and check it.
5. Fetch the whole vault into the empty folder, and wait for the command to end:

   ```sh
   docker run --rm --network <network> -v <new client folder>:/data -v <new vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault fetch --force --write-settings
   ```

   `--force` replaces the client's own database, not the one on your server. Keep `--write-settings`: without it, version 1.0.43 [has been reported](https://github.com/vrtmrz/obsidian-livesync/issues/1304) to go on with an empty database and delete notes. If the command fails, do not start the client's `daemon`. If the settings are right, correct the cause and run the same command again. If the address or another setting is wrong, start again from step 3 with two more new folders, and copy `.livesync/ignore` again. Do not empty these ones: the record of the failed fetch is in the hidden `.livesync` folder. `setup` and `remote-set` refuse to run after a failed fetch.

   Then check that every note is there. Compare the number of notes with a device's, leaving out what `.livesync/ignore` lists, and open a few. This counts them:

   ```sh
   find <new vault folder> -name '*.md' | wc -l
   ```

   Two kinds of note can be missing. The client never writes a note with any of `# ? \ " : < > | *` in its name: rename it on a device. A note with an unresolved conflict can be left out too: settle it on a device. Then start again from step 3 with two more new folders.

   If any other note is missing, stop here. The notes in your database and on your devices are as they were.
6. Set `"liveSync": true` in `<new client folder>/.livesync/settings.json`, so that a moved card arrives in about a second. That file holds your passwords: keep it private. Then start the client's `daemon`, with the same two folders and the same user:

   ```sh
   docker run -d --name livesync-client --network <network> -v <new client folder>:/data -v <new vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault daemon
   docker logs -f livesync-client
   ```

   Watch its log and a device for a few minutes. If notes disappear, or many change at once, run `docker stop livesync-client` and leave it stopped. Then follow "Deleted everywhere" in [Restore notes](#restore-notes-beside-livesync).
7. Put back rolecrawl's `data/` folder from before the test: rename `data/` to `data-test/`, then `data-before-test/` to `data/`. Set `VAULT_DIR` in rolecrawl's `.env` to the new vault folder, then start rolecrawl with `docker compose up -d`.
8. Move a card on your phone to **To draft**. The setup works when the watcher on the server picks it up and the card moves to **Drafting** on your phone.

### A note that stops syncing

When the same line of a note changes on two sides at once, neither wins. Each side keeps its own text, and later edits on the device stop reaching the server. The client's log says nothing by default. So if a card differs between the server and your phone, look for a conflict. Stop the client first, as only one may use its folder at a time:

```sh
docker run --rm -v <client folder>:/data -v <vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault info "<note>"
```

`<note>` is the note's path in the vault. A conflict shows under `conflictCandidates`, with each revision. Save a copy of both texts before you settle it. The README's way is `resolve "<note>" <revision>`, which keeps the revision you name and is untested. Then start the client again.

### Restore notes beside LiveSync

Keep your backup until every note is back on every device.

First look for the note on another device. If it is still there, only the server has lost it. If it has gone there too, it was deleted everywhere.

| What happened | What to do | Why |
|---|---|---|
| **Missing on the server alone** | Stop the client, and keep it stopped until every file is back. Then start it | When it starts, a file it knew and cannot find counts as deleted. Half a restored folder looks like many deletions |
| **Deleted everywhere** | Put the notes back on a device, in its vault folder, with Obsidian open. Or put them back on the server with the client running. Never put them back on the server with the client stopped | The database has them as deleted. A file put back while the client is stopped stays on the server alone, until you `touch` it with the client running. A file that appears while it runs is saved as a new version |
| **One note, back to an earlier version** | Restore it with the client running | The client sees the change at once and sends it. A note restored with the client stopped is kept as well, but it ends in a conflict when a device has changed the note too |

For notes deleted everywhere, put back two or three first. Open them on another device, and restore the rest only when their text is there.

After any restore, open a restored note on another device and check its text. If the note is there with the wrong text, paste the right text into it in Obsidian. If the note is not there, create it in Obsidian on a device and paste its text from the backup.

### Hidden files and unchanged dates

Two more things LiveSync does:

- **Hidden files are separate.** rolecrawl writes two files in the vault's `.obsidian` folder: `snippets/job-tracker.css`, for the board's colours, and `types.json`. The command-line client leaves hidden files out, so copy the snippet to one of your devices yourself. In place of `types.json`, [set the type of `status`](#a-device-that-gets-no-obsidian-folder) on each device. [The bin](applications.md#the-bin), `.bin`, is hidden too, so it stays on the computer rolecrawl runs on. So does `.applied`, the file that says you may have applied for a role. When you rename such a role's folder on another device, that file stays behind. The date in `applied` goes with the note, so its documents still [never go to the bin](applications.md#what-is-deleted-and-what-never-is). When that date is empty, fill it in before you rename the folder. The plugin's Hidden File Sync, which is optional, can take it to the others. Name what it should sync, as ["An empty target list includes every otherwise eligible hidden file."](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/tips/hidden-file-sync.md) It can scan at an interval you set, so a change may arrive late.
- **An edit with an unchanged date and size can be missed.** LiveSync's settings page says that such an edit, made outside Obsidian, ["can therefore go undetected by ordinary start-up"](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md). Its setting "Strict content check on startup" closes that gap.

### What rolecrawl does to stay out of the way

rolecrawl is written to sit beside a sync tool. It waits until a note has been still for three seconds, and writes each new note once. It changes one property at a time, and never touches what you type in `motivation` or under "My notes" in a role's `Index`. Researching a role again does replace the text of its `Company` note and the prepared sections of `Application`. What was there moves to "Earlier research" in the same note, so keep your own remarks in My notes.

<a id="a-device-that-gets-no-obsidian-folder"></a>

## 🔤 A device that gets no .obsidian folder

[`Status values.md`](reference.md#in-your-vault) holds every status as a list, and `.obsidian/types.json` tells Obsidian that `status` is text all the same. When your sync tool leaves out `.obsidian`, the note reaches a device and that file does not. Obsidian there may then take `status` for a list, and save a card you move as one. rolecrawl still reads it, and the card stays in its column. The table views show an error in place of its status.

So do this once on each such device, before the note reaches it if you can:

1. Open any role's `Index`, and click [the icon beside `status`](https://obsidian.md/help/properties).
2. Choose **Property type**, then **Text**. **Automatic (Text)** sets nothing, so it is not enough.

The board's colours do not reach the device either. Copy `.obsidian/snippets/job-tracker.css` there yourself.

<a id="a-vault-in-icloud-drive-or-onedrive"></a>

## 📓 A vault in iCloud Drive or OneDrive

iCloud Drive on a Mac, and OneDrive on Windows, can remove a file's contents from your computer to save space. The file stays in the folder as a placeholder, and its contents are downloaded when a program opens it. Your vault must be kept downloaded for rolecrawl to watch it.

The watcher is the part of rolecrawl that looks at the board, every two seconds. Those looks never open a placeholder, so they download nothing behind your back. On Windows, a download you did not ask for would also [show you a notification](https://learn.microsoft.com/en-us/windows/win32/cfapi/build-a-cloud-file-sync-engine). The watcher leaves the note unread instead, so a card you move there is not acted on.

It logs the note's name once, and `Status.md` says how many notes it skips. The watcher still counts as working: the other cards carry on, and `./rolecrawl schedule --show` says the board is being watched. Once a note is downloaded, the watcher reads it again. Adding a card and drafting one read the notes they need, as a run does.

To keep the vault downloaded:

| Where the vault is | What to do |
|---|---|
| iCloud Drive, on a Mac | In Finder, Control-click the vault's folder and choose Keep Downloaded. Turning off Optimise Mac Storage in iCloud's settings keeps every file downloaded |
| OneDrive, on Windows | In File Explorer, right-click the vault's folder and choose Always keep on this device |

A run, `init`, `calibrate` and `export` read your notes because you asked them to, so the system may download a placeholder for them. Where it does not, the command stops and says which note, or how many. A note in the cloud is never read as an empty one.

To see that it worked, open `Status.md` a minute later. Its line about notes that are only in the cloud is gone.

---

**Next:** [Alerts](alerts.md) · [All guides](README.md)
