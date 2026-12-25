<!-- Diátaxis: how-to -->
[Guides](README.md) › [On a server](README.md#on-a-server) · 4 minutes to read

# Move LiveSync to your real database

For when [every check on a copy](livesync.md#test-it-on-a-copy) has passed. You set up a new client, fetch your notes into a new folder, and only then let it change anything.

> [!WARNING]
> Never point the client that you tested with at the real database. It remembers the files of the copy, and those it cannot find would be deleted on every device.

Stop at the first step that fails. Until [the client is started](#4-start-it), nothing here changes a note in your database.

In the commands, replace [what is in angle brackets](livesync.md#what-you-run).

<a id="steps"></a>

## 👣 Steps

### 1. Back up again

1. Stop rolecrawl with `docker compose stop`. Run `docker stop livesync-client` and `docker rm livesync-client` for the client. `docker ps` must list neither.
2. Back up [as before](livesync.md#1-back-up), into a database with a new name.
3. Compare `doc_count` in both databases, at `http://<address>/<database>`. It must be the same.
4. Compare `pbkdf2salt` in the document that you copied by hand, at `http://<address>/<database>/_local/obsidian_livesync_sync_parameters`. It must be the same too, or the backup can never be decrypted.
5. Open a few notes in the copied folder, and compare how many there are.

### 2. Set up a new client

> [!WARNING]
> Never empty a used folder in place of making a new one. The client's memory is in the hidden `.livesync` folder, which is easy to leave behind.

1. Make two new folders, one for the vault and one for the client. Keep the old ones until the end.
2. Copy across only `.livesync/ignore`, if you have one, into the new vault folder.
3. List both folders:

   ```sh
   ls -lan <vault folder> <client folder>
   ```

   Nothing but `.livesync` may be in them. The line that ends in a single `.` shows each folder's owner, which must be [the user that rolecrawl runs as](deployment.md#folders).
4. Make the settings, answer with the passphrase of your setup URI, and list the database:

   ```sh
   docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli init-settings /data/.livesync/settings.json
   docker run --rm -it -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli setup "<your setup URI>"
   docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-ls
   ```

If the first says `Settings file already exists`, go on to `setup`. Go on from there only if the database marked `active` is the real one, at an address the container can reach.

#### Change the address

Only if the container cannot reach the address that `remote-ls` shows. `couchdb:5984` is CouchDB's name and port on the Docker network. Afterwards, run `remote-ls` again:

```sh
docker run --rm -v <client folder>:/data --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli remote-set <id> 'sls+http://<user>:<password>@couchdb:5984/?db=<name of the real database>'
```

### 3. Fetch your notes

```sh
docker run --rm --network <network> -v <client folder>:/data -v <vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault fetch --force --write-settings
find <vault folder> -name '*.md' | wc -l
```

`--force` replaces the client's own database, not yours. Never leave out `--write-settings`, as notes [have been deleted](https://github.com/vrtmrz/obsidian-livesync/issues/1304) without it.

**If it fails,** do not start `daemon`. Mend the cause and run it again. If the address or a setting was wrong, go back to part 2 with two more new folders.

**Compare the count with a device's,** without the folders that `.livesync/ignore` lists, and open a few notes. Two kinds can be missing:

- A note with one of `# ? \ " : < > | *` in its name
- A note with a conflict that nobody settled

Mend those on a device, and go back to part 2 with two more new folders. If any other note is missing, stop here. Your database and devices are as they were.

### 4. Start it

1. Set `"liveSync": true` in `.livesync/settings.json` in the client's folder. It holds your passwords, so keep it private.
2. Start the client, and watch it and a device for a few minutes:

   ```sh
   docker run -d --name livesync-client --network <network> -v <client folder>:/data -v <vault folder>:/vault --user <user>:<group> ghcr.io/vrtmrz/livesync-cli:<version>-cli --vault /vault daemon
   docker logs -f livesync-client
   ```

3. Delete an older `data-test/` if you have one. Then rename rolecrawl's `data/` to `data-test/`, and `data-before-test/` to `data/`.
4. Set `VAULT_DIR` in `.env` to the new vault folder, and run `docker compose up -d`.
5. On your phone, move a card into **To draft**. It works when the card goes on to **Drafting** there.

<a id="if-something-goes-wrong"></a>

## 🚨 If something goes wrong

### Notes disappear, or many change at once

Run `docker stop livesync-client`, and leave it stopped. Then [put the notes back on a device](livesync.md#restore-notes).

### "The remote database has been rebuilt or corrupted since we have synchronized last time"

LiveSync says that to a client it does not know, when `daemon` ran before the notes were fetched. Run `docker stop livesync-client` and `docker rm livesync-client`, and go back to part 2 with two more new folders.

---

**Next:** [Syncing your vault](vault-sync.md) · [All guides](README.md)
