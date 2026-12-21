<!-- Diátaxis: how-to -->
# Running and fixing it

How to keep rolecrawl running on your own computer, and what to check when something goes wrong. For a server, see [Running on a server](deployment.md).

## Running it

- **On a server:** to run it on a machine that is always on, in a container, see [`docs/deployment.md`](deployment.md).
- **Schedule:** `./rolecrawl schedule` writes one timer from `run_days` and `run_times` (`Persistent=true`), and one service that watches the board. Each run looks for new companies first when `discover_every_days` says it's due, then collects straight after.
- **The watcher:** `rolecrawl-watch.service` runs while you're logged in and starts again if it stops with an error. To keep it running when you're logged out, run `loginctl enable-linger` once.
- **Node:** a scheduled run and the watcher start with a bare `PATH`, so for Claude Code's hooks and the cover letter's prose check they add the newest Node that nvm installed, from `NVM_DIR` or else `~/.nvm`. Node installed another way is found on the `PATH` as usual.
- **Off or asleep at those times:** the run starts as soon as the PC wakes or you log in. It first waits up to 10 minutes for the network.
- **Network problems:** if the run collects nothing, or more than 80% of sources are down, it stops without changing anything.
- **Failures:** a run that stops says why in `Status.md` beside the tracker, in a desktop alert, and at `notify_url` and `heartbeat_url` if you set them ([Alerts](how-it-works.md#alerts)). A crash also triggers `rolecrawl-failed.service`.
- **Logs:** `pipeline.log` and `discover.log` in `~/.local/state/rolecrawl/logs/`, with timestamps. The watcher logs to the journal.
- **Disk:** each run's adverts (about 350 MB) and discards files are deleted after `keep_run_files_days`. Claude's verdicts (`~/.local/share/rolecrawl/reviews/<date>_reviewed.json`) are kept, because calibration reads them all.
- **Upgrading:** `git pull`, read the [release notes](../CHANGELOG.md), then run `./rolecrawl init`. It is safe to run any number of times. After a breaking change (a new major version) it shows what it will move or convert, backs it up and asks first; until then, other commands stop and say so. Version 3 renamed the project from agentic-job-scout, and version 4 converted role notes to the Company and Application layout. Then `./rolecrawl schedule` to pick up any change to the services.
- **Where your files live:** your settings in `~/.config/rolecrawl/`, what's worth backing up in `~/.local/share/rolecrawl/`, history between runs in `~/.local/state/rolecrawl/`, and adverts a run can fetch again in `~/.cache/rolecrawl/`. None of it is in the project, so updating or deleting the code can't lose it. [Customising](customising.md#where-your-files-live) has the details.

```sh
./rolecrawl schedule --show                          # when it runs
systemctl --user list-timers 'rolecrawl*'            # when it runs next
systemctl --user start rolecrawl.service             # run now in the background
./rolecrawl schedule --off                           # stop the scheduled runs and the watcher (without systemd, remove the cron lines)
journalctl --user -u rolecrawl-watch.service -n 50   # what the watcher did with your cards
tail -50 ~/.local/state/rolecrawl/logs/pipeline.log  # what the last timed run did
```

## Fixing it

| Problem | What to check |
|---|---|
| A run stops with "config.toml needs fixing" | Fix each setting it lists; [`docs/configuration.md`](configuration.md) says what each one takes. `./rolecrawl init` checks it again without running. A command's `--help` still works while the file has mistakes. |
| A command stops with "evidence_file in config.toml names …, which isn't there" | Run `./rolecrawl init` to make an evidence file to fill in, or set `evidence_file` to where yours is. |
| `./rolecrawl calibrate` stops with "There's no tracker at …" | Check `vault` and `tracker_folder` in `config.toml`. If they're right, `./rolecrawl tracker` makes the tracker there. |
| A command stops with "config.toml isn't valid TOML" | It names the line with the mistake: check the quotes, commas and brackets there. If it says the file isn't saved as UTF-8, save it again as UTF-8 in your editor. |
| No notification after a scheduled run | Open `Status.md` beside the tracker: it shows the last run and, if the last attempt stopped, why. Then `./rolecrawl schedule --show`. The PC may have been off; the run happens when it wakes. |
| "Job search failed" alert | `tail -50 ~/.local/state/rolecrawl/logs/pipeline.log`. "no network" or "sources down" means it changed nothing and will try again tomorrow. |
| "The run stopped: Claude isn't signed in" | Run `claude` once in a terminal and sign in. On the `api` backend, check the key in `~/.config/rolecrawl/env` and your Console credit balance. Nothing was remembered as seen, so the next run covers the same adverts. |
| You moved a card to Generate and nothing happened | The watcher isn't running: `systemctl --user status rolecrawl-watch.service`, and `./rolecrawl schedule` to start it. If it is running, `journalctl --user -u rolecrawl-watch.service -n 50` says what it saw. A card is left alone for a few seconds after it changes, so a sync can finish. |
| A card went back to Generate by itself | Drafting is waiting because Claude can't be reached (not signed in, a usage limit, the month's budget). The role's `Application` note says which, and it's drafted once that's fixed. |
| A card is in Draft failed | The end of the role's `Application` note's Log says which check failed. Edit the HTML and save it to have it checked again, or move the card to Generate for a new draft. |
| `./rolecrawl check`, or a draft, stops saying it needs poppler or Node.js | Install the tool it names: `sudo dnf install poppler-utils` or `sudo apt install poppler-utils` for poppler, `sudo dnf install nodejs` or `sudo apt install nodejs` for Node.js, which the cover letter's prose check uses. A Node that nvm installed is found too. Then check again, or move the card back to Generate. |
| A draft stopped with "no Chromium or Chrome found" | Install `chromium` (see [Prerequisites](../README.md#prerequisites)), then move the card back to Generate. |
| `./rolecrawl draft` or `./rolecrawl restore` stops with "changed while" | The role's `Index` note changed as the command started, perhaps from a sync or your own move. Check the card is where you want it, then run the command again. |
| You moved a card to Not applying by mistake | `./rolecrawl restore "<Company>"` brings it back from `Archive/`. |
| A role you expected never appeared | Search for it in `~/.cache/rolecrawl/listings/<date>_discards.jsonl` to see which rule dropped it, or in `~/.local/share/rolecrawl/reviews/<date>_reviewed.json` to see Claude's reason. The run note's "Check the rules" list shows roles with titles like yours that a rule dropped. |
| A role's `Application` note doesn't list its documents | The list is refreshed on every run and by `./rolecrawl check`. If you set `documents_dir`, check it points at the right folder, and that the role's documents folder has the same name as its folder in the vault. |
| A role was rejected but should be reviewed again | Remove its URL from `~/.local/state/rolecrawl/seen.json`. |
| Pills don't show in the tracker | Turn the `job-tracker` CSS snippet off and on in Obsidian's Appearance settings. |
| `./rolecrawl discover`, or `discover.log`, says it couldn't download the employer registry, or needs git | Discovery downloads the registry with git about once a week. Install git if it names it, and check the internet connection. A run still collects from the companies you have, and discovery tries again on the next run. |
| A source keeps returning nothing | The run note names it under "Sources". The company may have moved job board: add its new job board to `~/.local/share/rolecrawl/companies.json`. |
