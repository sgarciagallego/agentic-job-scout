<!-- Diátaxis: explanation -->
# 0046. Numbers as the language writes them

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0036](0036-drafts-keep-to-the-limits-in-the-evidence.md) (the years beside a skill).

## 🧩 Context

The claim check looks for each number of a draft in the person's evidence. It read every number as English writes it. So "1.000" in a German CV, a thousand, failed beside "1,000", and "1,5 %" was read as 15.

It also let a false claim through. A line for the whole career gave six years, and the master CV said "engineer with six years' experience in React". A draft takes its summary from there, so the claim vouched for itself.

Unicode's [CLDR 48](https://raw.githubusercontent.com/unicode-org/cldr-json/48.0.0/cldr-json/cldr-numbers-full/main/de/numbers.json) gives the signs each language writes in a number.

## 🎯 Decision

**We will read a number as the document's language writes it, from CLDR.** That covers a comma as the decimal sign, and a full stop between thousands. [The claim check](../../application-rules.md#the-claim-check) says where the language comes from.

**A number that makes sense two ways is read both ways.** Beside a German document, "1.000" in the evidence is a thousand and a decimal. Evidence can be in either language, and nothing says which.

**A short decimal with a comma only warns when the evidence never gives it.** It passed before, read as 15. The word after it may be a size, as in "1,5 Mio. €" for "€1.5m", and the check does not read those. A true number must not start to cost a draft.

**A total for the whole career is not years in a tool.** A summary's count is left out when it is that total, or one year more. Any other line that gives the tool its years still counts.

We rejected:

- **A setting for the number format.** The page's `lang` and the `locale` setting already name the language, so it could only disagree with them.
- **A list of the words for a size, from CLDR.** Tried for some 40 languages, it read ordinary words as sizes. "40 Tische" (tables) then vouched for "40.000 Gäste", as "tis" is a thousand in Czech. A false number that passes is worse than a true one that warns.
- **A failure for every decimal without support.** With no such list, "1,5 Mio. €" would then fail beside "€1.5m".
- **Leaving out every count at or above the total.** "Experience: two years in retail" is no total, and a true "six years" then warned.

This was checked against the [code](../checklists/code.md), [CVs and cover letters](../checklists/applications.md), [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Nothing is breaking, and English is read as before. There is no new setting or dependency. A master CV in another language needs its `lang` set.
- Reading a number both ways can let a false one through: a German "1.000" passes beside a decimal "1.000".
- Some true numbers still fail: "1 000" beside "1,000", "1,000" in an English letter beside a German "1.000", and "150 Tsd." beside "150,000". The number then goes in `Evidence.md` as the draft writes it.
- A false short decimal only warns.
- Some false years still pass: "React (six years)" in a draft, or a summary's count when no line gives a total.
- A true count can warn when only a summary gives it. The warning says which line to add.
- The lists are copied from CLDR by hand, so a language that is missing is read as English.
