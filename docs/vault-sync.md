<!-- Diátaxis: how-to -->
# Syncing a LiveSync vault to a server

For running rolecrawl on a server, see [Running on a server](deployment.md). This page is for one case: your vault syncs with the Obsidian plugin Self-hosted LiveSync. On the server it then exists as CouchDB documents, not as the Markdown files rolecrawl reads and writes.

The plugin's author publishes a command-line client built from the same code. Its `daemon` command keeps a folder and the database in step in both directions ([the LiveSync command-line client's README](https://github.com/vrtmrz/obsidian-livesync/blob/main/src/apps/cli/README.md)). Run it as its own container, sharing the vault's folder with rolecrawl. Leave the CouchDB documents themselves alone: the format is not a stable interface, and with encryption on it cannot be written by hand.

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
   - **A copy made by CouchDB replication cannot be decrypted** until you also copy the `_local/obsidian_livesync_sync_parameters` document, which replication leaves behind. It holds the encryption salt.
   - **The real database refuses a new device at first** ("The remote database is locked and this device is not yet accepted"). That is LiveSync's normal handling of an unknown device. Run `fetch --force --write-settings` into an empty folder, then start the daemon.

4. Pin the image to a version close to your plugin's, never `latest`. Limit how often it restarts automatically. Its start-up check stops when many files look missing, and an endless restart loop would get past that.
5. Limit it to the tracker's folder if its ignore file allows, so a fault cannot reach the rest of your vault.

rolecrawl is written to sit beside a sync tool. It waits until a note has been still for three seconds, and writes each new note once. It changes one property at a time, and never rewrites what you've typed.

## A vault in iCloud Drive or OneDrive

iCloud Drive on a Mac, and OneDrive on Windows, can remove a file's contents from your computer to save space. The file stays in the folder as a placeholder, and its contents are downloaded when a program opens it. Your vault must be kept downloaded for rolecrawl to watch it.

The watcher looks at the board every two seconds. Those looks never open a placeholder, so they download nothing behind your back. It leaves the note unread instead, so a card you move there is not acted on. It logs the note's name once, and `Status.md` says how many notes it skips. Once a note is downloaded, the watcher reads it again. Adding a card and drafting one read the notes they need, as a run does.

To keep the vault downloaded:

| Where the vault is | What to do |
|---|---|
| iCloud Drive, on a Mac | In Finder, Control-click the vault's folder and choose Keep Downloaded. Turning off Optimise Mac Storage in iCloud's settings keeps every file downloaded |
| OneDrive, on Windows | In File Explorer, right-click the vault's folder and choose Always keep on this device |

A run, `init`, `calibrate` and `export` read your notes because you asked them to, so the system may download a placeholder for them. Where it does not, the command stops and says which note, or how many. A note in the cloud is never read as an empty one.

