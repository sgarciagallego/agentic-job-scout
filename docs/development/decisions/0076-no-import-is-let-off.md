<!-- Diátaxis: explanation -->
# 0076. No import is let off

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

[Decision 0070](0070-imports-point-one-way.md) gave every module a layer, with a test that fails on an import from a higher one. 22 imports broke the rule on that day. They went on a list in `scripts/layers.toml`, which the test let off and which could only get shorter. An exception on the [workflow page](../workflow.md#keeping-the-standard) allowed for it, as no other check here may have a list of ignored failures.

The list is now empty. The package has 91 modules and 651 imports, and each of them points to its own layer or a lower one. No loop is left inside a layer.

An empty list still lets something through. The test could never tell that an import was added to it, so the review had to notice.

[Packwerk](https://github.com/Shopify/packwerk/blob/main/USAGE.md) and [ArchUnit](https://www.archunit.org/userguide/html/000_Index.html#_freezing_arch_rules), whose lists 0070 took as its model, keep one for the time that old faults remain.

## 🎯 Decision

**1. The list goes,** and with it the code that read it and the two messages about an entry that was out of date. Any import from a higher layer, and any loop inside a layer, now fails the test.

**2. The exception on the workflow page goes too.** No check in this project has a list of ignored failures.

**3. The rest of decision 0070 stays as it is.** That is the six layers, what counts as an import, and a test of our own as the check. It goes on covering a pull request whose only Ask change gives a module its layer.

### Rejected

| Option | Why not |
|---|---|
| Keep the empty list for the next time | Someone in a hurry would use it, and nothing but a reader would stop them. Both ways out are open without it: move what the lower module needs down, or pass it in |
| Keep it, with a test that it is empty | The same rule as no list at all, with more code to read |

## 📈 Consequences

- A change that needs an import the wrong way has to move code first. That is more work on that day.
- The test reads import lines alone. [The page on the code](../pipeline.md#the-code) says what it does not see.
- Users see no change, and there is nothing to do.
- It was checked against the checklists for code, contributing and documentation. No dependency is added.
