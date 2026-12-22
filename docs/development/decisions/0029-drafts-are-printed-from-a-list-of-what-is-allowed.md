<!-- Diátaxis: explanation -->
# 0029. Drafts are printed from a list of what is allowed

## Status

Accepted, 2026-12-22

## Context

Claude writes the HTML of a tailored CV and the text of a cover letter. Both are written after reading an advert, which is a stranger's text. A browser on your computer then turns the page into a PDF.

The page can also hold private values. You keep them in `secrets_file`, such as a portfolio's password, and write `[password]` where one goes. The value is put in as the PDF is made, so Claude never sees it.

Three things limit the choice:

- Your master CV is your own work, and has to print as you made it.
- rolecrawl uses the standard library only.
- A draft is yours to edit by hand before you print it again.

Guidance on this, all opened on 2026-12-22:

| Source | What it says |
|---|---|
| [OWASP, LLM05](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM05_ImproperOutputHandling.md) | "Treat the model as any other user, adopting a zero-trust approach" |
| [OWASP, input validation](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Input_Validation_Cheat_Sheet.md) | "Define what the application accepts and reject values outside those rules. Do not try to recognize every malicious string." |
| [OWASP, cross-site scripting](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.md) | "Prefer safe APIs that treat data as text." For HTML that people write, it advises a maintained sanitiser |
| [W3C, Content Security Policy](https://www.w3.org/TR/CSP3/) | A policy "is not intended as a first line of defense against content injection vulnerabilities" |
| [Chromium, proxy support](https://chromium.googlesource.com/chromium/src/+/HEAD/net/docs/proxy.md) | This computer's own addresses skip a proxy, unless `<-loopback>` is in the bypass list |
| [RFC 6761](https://www.rfc-editor.org/rfc/rfc6761.txt) | Names ending in `.invalid` never exist |

## Decision

**1. What Claude writes is rebuilt from a list of what is allowed.** We will read it with Python's `html.parser` and write it again. An element, attribute or address is kept when `safe_html.py` lists it, or when it stands in your master CV. Everything else is left out. The list has what a CV needs: text, lists, tables, simple icons, and web, mail and phone links. Images and fonts are put in the page only when your master CV names them.

**2. A private value is filled in only as text, and only when a file of your own asks for it.** A file asks by holding the name in brackets, such as `[password]`. These files count:

- your master CV, outside its comments
- the files `writing_guides` names
- `candidate`, `elevator_pitch`, `personal_values`, `personal_interests` and `right_to_work` in `config.toml`
- a line you added to your own copy of `prompts/draft-letter.md` or `prompts/draft-cv.md`

`Evidence.md` and a role's notes do not count, because text from an advert can reach them. An attribute gets a value only when your master CV has that same attribute. A draft that holds a name anywhere else fails its check, which says what to do.

**3. The browser that prints has no way to the network.** We will start it so that no name is found, and so that every address goes to a proxy that cannot exist. The page's policy also lets it load nothing. This is a second wall, and the list does not rely on it.

### Rejected

| Option | Why not |
|---|---|
| A list of what to take out | It has to name every harmful form, and HTML gains new ones |
| Only the page's policy, or only the browser's options | Neither decides which text a private value goes into |
| A sanitiser package, such as [nh3](https://github.com/messense/nh3) | It would be a new dependency, and could not know what is yours in the master CV without the same code around it |
| Claude answers in plain text or Markdown | A tailored CV could not keep your master CV's layout |
| Fill in every name in `secrets_file` | A stranger's text could then choose which of your values a PDF holds |
| Let "My notes" ask for a value | The same note can hold text pasted from an advert, and nothing tells the two apart |

## Consequences

**What becomes easier.** A new kind of HTML is left out until someone adds it to the list. Which values can reach an employer is read from a few files of your own.

**What becomes harder:**

- **A value named only in "My notes" is not filled in,** and a draft that uses it fails its check. Write its name in your master CV or in a writing guide.
- A draft you edit by hand keeps only what the list has. A new style sheet, relative link or image file has to be in your master CV first.
- Attributes that point at another element's text, such as `aria-labelledby`, are left out, even from your master CV. The page looks the same.
- rolecrawl maintains its own list, where OWASP advises a maintained package. `tests/test_safe_html.py` holds the cases it must pass.
- A value you asked for can still stand in text that is hard to see. No check looks for that, so read a draft before you send it.

**It is not a breaking change.** No setting or saved file changes its form, and the master CV prints as before.

The docs gain "What a draft may hold" in [CVs and cover letters](../../applications.md#what-a-draft-may-hold), a row for each new message in [Operations](../../operations.md), and rows in the [threat model](../threat-model.md). It was checked against the checklists for CVs and cover letters, personal data, terminal output and documentation.
