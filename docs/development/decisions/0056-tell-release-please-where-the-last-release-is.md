<!-- Diátaxis: explanation -->
# 0056. Tell release-please where the last release is

## 🚦 Status

Accepted, 2026-12-24.

## 🧩 Context

A co-author line was taken out of 16 commit messages on `main` on 24 December 2026. No file, author or date changed. A commit's ID covers its message and the commit before it. So every commit from the first of those onwards got a new ID, 79 in all.

The release tags are protected and were left alone. So the tags from v5.1.0 to v5.14.0 name commits that are no longer on `main`, though each holds the same files as its counterpart there.

release-please finds the last release by its commit, and gathers the changes made after it. It could not find 5.14.0, so it took every commit since the first. The release pull request went from 5.14.1 to 6.0.0, because old breaking changes were in it again.

Its documentation has a setting for this. `last-release-sha` lets you "manually set the commit sha release-please will use from which to gather commits for the current release". It is "never ignored: remove/change it once a good release PR is merged" ([manifest releaser](https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md#configfile)).

## 🎯 Decision

**We will set `last-release-sha` in `release-please-config.json` to the commit on `main` that made 5.14.0, and take it out after the next release.** What to do in such a case is in [Releases and CI](../releases-and-ci.md#releases).

We rejected two other ways:

- **Moving the tags to the new commits.** People and images are pinned to them, and a tag that moves is what the protection is there to prevent.
- **Correcting the release pull request by hand.** release-please writes it again on every push to `main`.

This was checked against the [dependencies, workflows and releases](../checklists/dependencies-and-releases.md), [documentation](../checklists/documentation.md) and [contributing](../checklists/contributing.md) checklists.

## 📈 Consequences

- The next release lists only what changed since 5.14.0, with the right version.
- Someone has to take the setting out after that release. Left in, it does nothing while the newest release is on `main`, and misleads whoever reads it.
- `git describe` on `main` finds no tag after v5.0.1 until the next release. Comparing two tags works as before.
- `git pull` stops in a clone made before that day. [Upgrade](../../operations.md#upgrade) says how to put it on the new `main`. Nobody who installed a release or an image has to do anything.
