<!-- Diátaxis: reference -->
# Checklist: personal data

Use this for any change that reads, stores, logs or sends something about the person using rolecrawl, or about people named in an advert. Whether a change handles personal data can't be told from its paths, so its tier is at least what `scripts/check_change.py` works out, and when it handles personal data in a new way you raise it to Ask tier yourself, with `Tier: Ask` in the body ([Workflow](../workflow.md)). The sources are listed in [Sources](../sources.md).

## In the code

- [ ] **Nothing specific to one person is hard-coded.** It is a setting (see the [settings checklist](settings.md)).
  Source: project rule, AGENTS.md's Never list.
- [ ] **No key, token or password is in the code, a test or a committed file.** The API key comes from the environment or its own file.
  Source: OpenSSF, Security-Focused Guide for AI Code Assistant Instructions, "Never include API keys, passwords, or secrets in code output, and use environment variables or secure vault references instead" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **Logs and error messages carry no personal details:** no CV text, evidence, salary floor or contact details. Name the file or the setting instead.
  Source: OpenSSF guide, "Avoid logging sensitive information of PII" and "do not expose internal details or secrets in error messages" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **Only what a step needs is sent to Claude or any other service,** and the README's [Data sources and terms](../../../README.md#data-sources-and-terms) says what Claude sees.
  Source: OpenSSF guide, Data Protection, "always prioritize data minimization" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).

## In the repository

- [ ] **No personal data is committed.** `tests/config.toml`, `tests/evidence.md` and `tests/golden.json` hold a fictional user and public adverts only.
  Source: project rule, AGENTS.md's Never list.
- [ ] **A test never reads the user's own folders.** Use `CFG` from `tests/support.py`, which moves every home path into the tests' temporary folder, never `config()`.
  Source: project rule, AGENTS.md's Never list and Gotchas.
- [ ] **Issue forms and the pull request template ask people to leave out their settings, CV and anything personal.**
  Source: project rule, [Commits, releases and CI](../releases-and-ci.md#the-repositorys-settings).

## In the vault

- [ ] **A role's notes hold only what the advert says about the people it names,** such as a recruiter's or hiring manager's name, and the README's Disclaimer tells the user to keep their vault private. A change that would store more about a named person is Ask tier: raise it yourself, as the script can't see it.
  Source: project rule, the README's [Disclaimer](../../../README.md#disclaimer) ("Your notes hold other people's names").
