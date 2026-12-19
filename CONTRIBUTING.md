# Contributing

Thanks for helping. Bug reports, fixes and new job sources are all welcome.

## Reporting a problem

Open an issue with the bug report form: what you ran, what you expected and what happened, the output of `./scout --version`, and the relevant lines from `~/.local/state/agentic-job-scout/logs/pipeline.log`. Leave out your settings and anything personal: a job title and a country are usually enough to reproduce a problem. For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Making a change

1. Set up the checks once, as [Development](README.md#development) in the README describes: Ruff, mypy, pre-commit and `pre-commit install`.
2. Follow the conventions and boundaries in [AGENTS.md](AGENTS.md). They're written for coding agents, but they're the project's rules for everyone. The pages in [docs/development/](docs/development/standards.md) give the standard behind each one, with its sources.
3. Add or update tests in the module's own test file, `tests/test_<module>.py`, such as `tests/test_gate.py` for `gate.py`. Shared helpers are in `tests/support.py`. A test never uses the network, Claude or your own settings.
4. Update the README and `docs/` in the same change. Don't edit [CHANGELOG.md](CHANGELOG.md): it's written from commit messages when a release is made.
5. Check it: `pre-commit run --all-files` must pass. After changing a rule or a prompt, run the golden review cases too (`JOB_PIPELINE_REVIEW=1 python3 -m unittest`, which uses your Claude plan).
6. Write commit messages as [Conventional Commits](https://www.conventionalcommits.org/), such as `fix(gate): keep remote roles that a board tags Hybrid`. The commit-msg hook checks them. A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool, and put what they must do after a breaking change in the `BREAKING CHANGE:` footer.

## Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`. It works out the next version from the commits (`fix` a patch, `feat` a minor version, `!` a major one), bumps `pyproject.toml` and adds the changelog entry. Tidy the entry in that pull request if it needs it, then merge it: that tags the version and publishes the GitHub Release.

Open a pull request against `main`. CI runs the same checks on Python 3.12 to 3.15 and checks every commit message.

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Licence

By contributing, you agree that your contribution is released under the [MIT licence](LICENCE).
