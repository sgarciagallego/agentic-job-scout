# Contributing

Thanks for helping. Bug reports, fixes and new job sources are all welcome.

## Reporting a problem

Open an issue with what you ran, what you expected and what happened, plus the relevant lines from `~/.local/state/agentic-job-scout/logs/pipeline.log`. Leave out your settings and anything personal: a job title and a country are usually enough to reproduce a problem. For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Making a change

1. Set up the checks once, as [Development](README.md#development) in the README describes: Ruff, mypy, pre-commit and `pre-commit install`.
2. Follow the conventions and boundaries in [AGENTS.md](AGENTS.md). They're written for coding agents, but they're the project's rules for everyone.
3. Add or update tests in `tests/test_pipeline.py`. A test never uses the network, Claude or your own settings.
4. Update the README and `docs/` in the same change, and add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) if a user would notice it.
5. Check it: `pre-commit run --all-files` must pass. After changing a rule or a prompt, run the golden review cases too (`JOB_PIPELINE_REVIEW=1 python3 -m unittest`, which uses your Claude plan).
6. Write commit messages as [Conventional Commits](https://www.conventionalcommits.org/), such as `fix(gate): keep remote roles that a board tags Hybrid`. The commit-msg hook checks them.

Open a pull request against `main`. CI runs the same checks on Python 3.12 to 3.15 and checks every commit message.

## Licence

By contributing, you agree that your contribution is released under the [MIT licence](LICENCE).
