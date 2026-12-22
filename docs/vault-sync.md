<!-- Diátaxis: how-to -->
# Syncing a LiveSync vault to a server

For running rolecrawl on a server, see [Running on a server](deployment.md). This page is for one case: your vault syncs with the Obsidian plugin Self-hosted LiveSync. That plugin keeps your notes in a CouchDB database. So on the server your vault is a set of database documents, not the Markdown files rolecrawl reads and writes.

Other sync tools keep plain files, and need nothing from this page. With [Syncthing](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst), a card you move reaches the server a little late: by default it collects changes for 10 seconds before it sends them. A change it did not notice waits for the full scan, once an hour. A note changed on two devices at once leaves a second copy with `.sync-conflict-` in its name, which then syncs everywhere. Compare the two, keep what you need and delete the copy.

The plugin's author publishes a command-line client built from the same code. Its `daemon` command keeps a folder and the database in step in both directions ([the client's README](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md)). Run it as its own container, sharing the vault's folder with rolecrawl:

- Its README says how to [run it with Docker](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md#docker) and how to [set up an empty vault from a setup URI](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md#1-bootstrap-a-new-headless-vault). The setup URI is the address that carries your LiveSync settings.
- Give both containers the same user ID. The client's image names no user, so it runs as root, and rolecrawl could not change the notes it writes. Start it with `--user`, or `user:` in a Compose file, and the ID rolecrawl runs as ([Folders](deployment.md#folders)).
- Give it two folders: the vault, mounted at `/vault`, and one of its own for its database and settings, mounted at `/data`. Both must belong to that user.

Leave the CouchDB documents themselves alone: the format is not a stable interface, and with encryption on it cannot be written by hand.

**What is tested.** One vault has been synced this way, with version 1.0.57 of the client (the image tag `1.0.57-cli`). The commands on this page come from the README of that version. The move to the real database, in [the section below](#move-to-your-real-database), has not been tested as written. Your version, encryption settings and network can behave differently, so step 3 has you check each point yourself.

A second writer on your vault can damage every device at once, because deletions sync too. People have reported faults in the client that [deleted files from the database at start-up](https://github.com/vrtmrz/obsidian-livesync/issues/1143). Before pointing it at your real database:

1. Back up: replicate the database to a second one in CouchDB, and keep a copy of the vault's folder from a device.
2. Point the client at the copied database, not the original, and at an empty folder. Know these first:

   - **A copy made by CouchDB replication cannot be decrypted** until you also copy the `_local/obsidian_livesync_sync_parameters` document, which replication leaves behind. It holds [the salt the encryption uses](https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/datastructure.md).
   - **A container may not reach your public sync address.** Give the client CouchDB's own address on the Docker network instead, such as `http://couchdb:5984`. Its `remote-set` command changes the address of a remote you name by its ID.
   - **A database can refuse a new device at first** ("The remote database is locked and this device is not yet accepted"). LiveSync does that for a device it does not know. Run `fetch --force --write-settings` with an empty folder, then start the daemon.

3. Check each of these against the copy:

   | Check | Why |
   |---|---|
   | Your setup URI works with your encryption and path obfuscation | It shares the plugin's code, but confirm it |
   | A note edited on your phone changes on the server, and how long it takes | This is the delay before a moved card is seen |
   | A new folder with several files written at once reaches Obsidian | rolecrawl creates a folder for each role. The client [can miss files written into a folder made a moment before](https://github.com/vrtmrz/obsidian-livesync/issues/1328) |
   | Files arrive with their contents, not empty | [Empty files have been reported](https://github.com/vrtmrz/obsidian-livesync/issues/835) |
   | Restarting the client several times deletes nothing | The client can take a file for deleted while it starts |
   | A note edited on two sides at once | See which side wins and whether a conflict is reported. LiveSync [merges only when the history it has "supplies a safe shared base"](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md) |

4. Name one version of the image, close to your plugin's, never `latest`.
5. Limit how often it restarts by itself. Its start-up check stops when more than ten files look missing, or more than a tenth of them in a large vault. A restart runs the check again, and it passes as soon as fewer are missing. The files still missing are then recorded as deleted, on every device. So stop the client before you restore or move the vault ([Restore notes](#restore-notes-beside-livesync)). The check does not protect a vault of ten files or fewer.
6. Keep the rest of your vault out of its reach, if you can. A `.livesync/ignore` file in the vault's root lists what the client leaves alone, in both directions. It has no way to say "only this folder", so list the other folders one by one. Restart the client after changing it.
7. When every check passes, [move to your real database](#move-to-your-real-database).

### Move to your real database

Never point the client you tested with at the real database. Its own database remembers the files of the copy. A file it remembers and cannot find counts as deleted, and that deletion reaches every device. So the real database gets a new client folder and a new vault folder, both empty.

These steps follow the client's README and have not been tested as written. Stop at the first one that fails. Until step 6 the client writes no note to your database.

1. Stop rolecrawl and the client, and leave both stopped. Check that neither is in the list `docker ps` prints.
2. Back up again, as in step 1 above. Your notes have changed since the first copy.
3. Make two new, empty folders, one for the vault and one for the client. Keep the old ones until you have finished, and copy nothing from them but `.livesync/ignore`, if you use it. It goes in the new vault folder.
4. Create the client's settings from your setup URI. In each command here, replace the parts in angle brackets. `<network>` is the Docker network CouchDB is on, and `<user>:<group>` the IDs rolecrawl runs as.

   ```sh
   docker run --rm -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli init-settings /data/.livesync/settings.json
   docker run --rm -it -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli setup "<your setup URI>"
   docker run --rm -v <new client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-ls
   ```

   The second asks for the setup URI's passphrase. The third lists the database the client will use. Go on only if it names the real one, at an address the container can reach. `remote-set` changes it.
5. Fetch the whole vault into the empty folder, and wait for the command to end:

   ```sh
   docker run --rm --network <network> -v <new client folder>:/data -v <new vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault fetch --force --write-settings
   ```

   `--force` replaces the client's own database, not the one on your server. Keep `--write-settings`: without it, a version of the client [went on with an empty database and deleted notes](https://github.com/vrtmrz/obsidian-livesync/issues/1304). If the command fails, do not start the client's `daemon`. Correct the cause and run the same command again.

   Then check that every note is there. Compare the number of notes with a device's, leaving out what `.livesync/ignore` lists, and open a few. This counts them:

   ```sh
   find <new vault folder> -name '*.md' | wc -l
   ```

   If any are missing, stop here. The notes in your database and on your devices are as they were.
6. Start the client's `daemon` with the same two folders and the same user. Watch its log and a device for a few minutes. If notes disappear, or many change at once, stop the client and restore from the backup.
7. Set `VAULT_DIR` in rolecrawl's `.env` to the new vault folder, then start rolecrawl with `docker compose up -d`.
8. Move a card on your phone to **To draft**. The setup works when the watcher on the server picks it up and the card moves to **Drafting** on your phone.

### Restore notes beside LiveSync

What you restore decides whether the client runs meanwhile:

| You restore | The client | Why |
|---|---|---|
| The whole vault, or a folder | Stopped until every file is back | When it starts, a file it knew and cannot find counts as deleted. Half a restored folder looks like many deletions |
| One note, to an earlier version | Running | A restored file keeps its old date. At its next start the client keeps the newer side, so your restored text would be replaced. While it runs, it sees the file change |

After either, open a restored note on another device and check its text. If the old text is not there, paste it into the note in Obsidian. For a folder of earlier versions, check each note this way, as the newer text can win when the client starts.

### Hidden files and unchanged dates

Two more things LiveSync does:

- **Hidden files are separate.** rolecrawl writes two files in the vault's `.obsidian` folder: `snippets/job-tracker.css`, for the board's colours, and `types.json`. The command-line client leaves hidden files out, so copy the snippet to one of your devices yourself. The plugin's Hidden File Sync, which is optional, can take it to the others. Name what it should sync, as ["An empty target list includes every otherwise eligible hidden file."](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/tips/hidden-file-sync.md) It can scan at an interval you set, so a change may arrive late.
- **An edit with an unchanged date and size can be missed.** LiveSync's settings page says that such an edit, made outside Obsidian, ["can therefore go undetected by ordinary start-up"](https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md). Its setting "Strict content check on startup" closes that gap.

### What rolecrawl does to stay out of the way

rolecrawl is written to sit beside a sync tool. It waits until a note has been still for three seconds, and writes each new note once. It changes one property at a time, and never touches what you type under "My notes" in a role's `Index`. A new research of a role does replace the text of its `Company` note and the prepared sections of `Application`. What was there moves to "Earlier research" in the same note, so keep your own remarks in My notes.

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
