<!-- Diátaxis: reference -->
# Checklist: personal data

Use this for any change that reads, stores, logs or sends something about the person using rolecrawl, or about people named in an advert. Whether a change handles personal data cannot be told from its paths. So its tier is at least what `scripts/check_change.py` works out. When it handles personal data in a new way, raise it to Ask tier yourself, with `Tier: Ask` in the body ([Workflow](../workflow.md)). The sources are listed in [Sources](../sources.md).

<a id="in-the-code"></a>

## 🐍 In the code

- [ ] **Nothing specific to one person is hard-coded.** It is a setting (see the [settings checklist](settings.md)).
  Source: project rule, AGENTS.md's Never list.
- [ ] **No key, token or password is in the code, a test or a committed file.** The API key comes from the environment or its own file.
  Source: OpenSSF, Security-Focused Guide for AI Code Assistant Instructions, "Never include API keys, passwords, or secrets in code output, and use environment variables or secure vault references instead" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **Logs, alerts and error messages carry no personal details:** no CV text, evidence, salary floor or contact details. Name the file or the setting instead. A settings error has a `summary` without your values, which is what an alert and `Status.md` get.
  Source: OpenSSF guide, "Avoid logging sensitive information of PII" and "do not expose internal details or secrets in error messages" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **Only what a step needs is sent to the AI or any other service,** and [What stays and what is sent](../../privacy.md#what-is-sent) says what that is.
  Source: OpenSSF guide, Data Protection, "always prioritize data minimization" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **Nothing about how rolecrawl is used, or how it crashed, is sent anywhere without the user's consent.** It collects none of it: a crash report stays in a file, and the user chooses whether to report it. `notify_url` and `heartbeat_url` are the user's own addresses.
  Source: clig.dev, "Do not phone home usage or crash data without consent" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)).
- [ ] **The [threat model](../threat-model.md) is still true.** A change that adds an input or an asset adds its row. One that closes a gap names what closes it, and takes the gap out of [Known gaps](../threat-model.md#known-gaps).
  Source: project rule, so that a reader can tell what is open.

<a id="in-the-repository"></a>

## 📁 In the repository

- [ ] **No personal data is committed.** `tests/config.toml`, `tests/evidence.md` and `tests/golden.json` hold a fictional user and public adverts only. In `src/rolecrawl/data/demo/`, the adverts are made up too, with `.example` addresses. A real answer in `tests/platforms/` names nobody ([Save an answer of a platform](../pipeline.md#save-an-answer-of-a-platform)).
  Source: project rule, AGENTS.md's Never list.
- [ ] **A test never reads the user's own folders.** Use `CFG` from `tests/support.py`, which moves every home path into the tests' temporary folder, never `config()`.
  Source: project rule, AGENTS.md's Never list and Gotchas.
- [ ] **Issue forms and the pull request template ask people to leave out their settings, CV and anything personal.**
  Source: project rule, [Commits, releases and CI](../releases-and-ci.md#the-repositorys-settings).

<a id="in-the-vault"></a>

## 📓 In the vault

- [ ] **A role's notes hold only what the advert says about the people it names,** such as a recruiter's or hiring manager's name. [What stays on your computer](../../privacy.md#what-stays-on-your-computer) tells the user to keep role notes private. A change that would store more about a named person is Ask tier: raise it yourself, as the script cannot see it.
  Source: project rule, [What stays on your computer](../../privacy.md#what-stays-on-your-computer) ("Role notes can name other people").
