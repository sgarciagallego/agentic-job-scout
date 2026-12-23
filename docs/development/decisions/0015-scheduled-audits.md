<!-- Diátaxis: explanation -->
# 0015. Scheduled audits

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

Some drift comes with no commit. A link breaks, a setting is changed on GitHub, or the model behind an alias moves. Other drift builds up over many changes that each look fine, such as a limit that nobody lowers. A check that runs on each change cannot see either kind.

What limits the design is that one person maintains the project. Findings must be few, and each must say what to do.

## 🎯 Decision

We will give each kind of drift one home:

- **What code can read inside the repository is a test,** run on every change.
- **What changes outside it is a scheduled audit** in `scripts/audit.py`. Each audit reports to one rolling issue. The audits cover the repository's settings, the dependencies, the links and quotations, and the limits.
- **What needs judgement is a quarterly review.** An issue with a checklist opens for the maintainer.

[Workflow](../workflow.md#keeping-the-standard) holds the rules, and [Commits, releases and CI](../releases-and-ci.md#scheduled-audits) describes each audit.

A test catches drift soonest. An issue stays as a record, while a red run is one email. A finding is a state, so no audit keeps anything from its last run, and nobody is told twice.

The links audit tries a page again only when trying again can help. It reports a 404, a 410, a name that does not resolve, a certificate that fails or a refused connection at the first try. It tries a timeout, a broken connection or a server error up to three times, then lists the page as one it could not check.

This note is also the design note for a change that only follows an audit or a quarterly review. It may:

- fix what one of them found, so that the project meets a rule it has
- move a limit down or the coverage floor up
- move a Scorecard floor or an expected setting, to match a decision that the maintainer records in the pull request
- update `REVIEWED_MODELS` after a golden run that passed on the new model

A fix that makes a design choice needs a note of its own.

We rejected:

- **Golden cases or an agent in CI.** They need a Claude credential as a secret, and spend money on a timer. An agent would also read untrusted pages with the repository's token in reach.
- **Mutation testing.** It is a new dependency for a weak signal at this size.
- **Fuzzing.** What OpenSSF Scorecard counts would need a new tool and a service.
- **The OpenSSF Best Practices badge.** It is a questionnaire answered once, so it shows no drift.
- **Signature files on releases.** Packages have PEP 740 attestations and images have signed provenance, which an audit verifies.
- **vulture.** Its README says that "code that is only called implicitly may be reported as unused" ([vulture](https://raw.githubusercontent.com/jendrikseipp/vulture/main/README.md)). That means false findings.
- **A link-checking action such as lychee.** It would be one more tool, and it does not check quotations.
- **Renovate.** Dependabot does the work. Only Renovate's rolling issue is copied.
- **Bots that close or lock quiet issues.** They would hide the audits' findings.
- **A commit to keep the schedules awake.** It needs an empty commit or a token that can write.
- **A licence scan on a timer.** A release's licence does not change, so it is checked when a pin moves.
- **Fedora's versions read by machine.** Its package API returned a build that was still in testing.

## 📈 Consequences

- Drift ends in an issue assigned to the maintainer. That takes up to a week for the repository's settings and the dependencies, and about a month for links and limits.
- The maintainer has up to four rolling issues and one quarterly issue to read. Quarterly is a judgement: no source gives a figure for a project with one maintainer.
- No secret, action or dependency is added.
- When the repository is quiet for 60 days, GitHub stops the schedules. Someone has to turn them on again, and nothing reports it.
- Some sites refuse automated readers, so some links are never checked by machine.
- Nothing changes for someone who runs rolecrawl, except that an image is rebuilt sooner after a security fix.
