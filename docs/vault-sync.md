<!-- Diátaxis: how-to -->
[Guides](README.md) › [On a server](README.md#on-a-server) · 5 minutes to read

# Syncing your vault

rolecrawl reads and writes plain Markdown files, so it works with any tool that keeps your vault in step as files. Find yours in the table.

<a id="find-your-sync-tool"></a>

## 🧭 Find your sync tool

| You sync with | What to know |
|---|---|
| Obsidian Sync | On your own computer, nothing more to do. A server needs [its headless client](https://obsidian.md/help/sync/headless) |
| iCloud Drive or OneDrive | [Keep the vault downloaded](#a-vault-in-icloud-drive-or-onedrive), or cards are not acted on |
| [Syncthing](#syncthing) | A card that you move arrives some seconds later |
| <a id="self-hosted-livesync"></a><a id="move-to-your-real-database"></a><a id="a-note-that-stops-syncing"></a><a id="restore-notes-beside-livesync"></a>Self-hosted LiveSync | On a server, [it needs a second container](livesync.md), and [some care](livesync-move.md) |
| A network share, or Git | Nothing more to do |

**On a phone,** the vault is there when your tool brings it, and moving a card works as on a computer. If the board has no colours, or shows an error in place of a status, see [A device that gets no .obsidian folder](#a-device-that-gets-no-obsidian-folder).

<a id="a-vault-in-icloud-drive-or-onedrive"></a>

## 📓 A vault in iCloud Drive or OneDrive

Both can take a file's contents off your computer to save space, and download them again when you open it. rolecrawl sets off no such download when it looks at the board. So it cannot see a card whose note is only in the cloud.

To keep the vault on your computer:

| Where it is | What to do |
|---|---|
| iCloud Drive, on a Mac | In Finder, Control-click the vault's folder and choose **Keep Downloaded** |
| OneDrive, on Windows | In File Explorer, right-click the vault's folder and choose **Always keep on this device** |

On a Mac, you can also turn off **Optimise Mac Storage** in iCloud's settings, which keeps every file.

To see that it worked, open `Status.md` a minute later. It no longer has a line about notes that are only in the cloud.

### What happens until then

The watcher leaves such a note alone, and goes on with the other cards. `Status.md` says how many it left. Once a note is downloaded, its card is acted on.

A run, `init`, `calibrate` and `export` may download the notes they need. Where they cannot, they stop and say which note, and never read it as an empty one.

<a id="syncthing"></a>

## 🔁 Syncthing

It [collects changes for 10 seconds](https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst) before it sends them. A change that it did not notice waits for its full scan, once an hour.

When a note is changed on two devices at once, you get a second copy with `.sync-conflict-` in its name, which then syncs everywhere. Compare the two, keep what you need, and delete the copy.

<a id="a-device-that-gets-no-obsidian-folder"></a>

## 🔤 A device that gets no .obsidian folder

Some tools leave out hidden folders, and `.obsidian` is one. rolecrawl puts two files in it: one has the board's colours, and the other tells Obsidian that `status` is text. Without that, the board still works, but the table views show an error in place of a status.

Do this once on each such device:

1. Open any role's `Index`, and click [the icon beside `status`](https://obsidian.md/help/properties).
2. Choose **Property type**, then **Text**. **Automatic (Text)** is not enough.
3. For the colours, copy `.obsidian/snippets/job-tracker.css` from your computer to the same place there.

<a id="hidden-files-and-unchanged-dates"></a>

### What else such a tool leaves behind

- **[The bin](undo.md#the-bin)** stays on the computer that rolecrawl runs on.
- **`.applied`,** which marks a role that you may have applied for, stays there too.

So before you rename such a role's folder on another device, fill in its date in `applied`. Its documents then [never go to the bin](undo.md#what-is-deleted-and-what-never-is).

With Self-hosted LiveSync, an edit made outside Obsidian that leaves a file's date and size as they were can be missed. Its setting "Strict content check on startup" finds those.

<a id="what-rolecrawl-does-to-stay-out-of-the-way"></a>

## 🤝 What rolecrawl does to stay out of the way

It waits until a note has been still for three seconds, and changes one property at a time. What you type in `motivation` or under "My notes", it never touches. [Beside a sync tool](development/shared-files.md#beside-a-sync-tool) has the rest.

---

**Next:** [Alerts](alerts.md) · [All guides](README.md)
