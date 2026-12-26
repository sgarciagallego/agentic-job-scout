<!-- Diátaxis: reference -->
# Checklist: CVs and cover letters

Use this for any change to drafting (`draft.py`, `render.py`, `master_cv.py`, the drafting prompts) or to the checks (`check_docs.py`, `pdf_pages.py`, `page_text.py`, `verify_claims.py`). The rules themselves are in [Drafting and checking an application](../../applications.md) and [The rules for CVs and cover letters](../../application-rules.md), the sources for every item here. This list is what to confirm a change keeps.

<a id="drafting"></a>

## 📝 Drafting

- [ ] **A draft is built only from the user's own `Evidence.md`, master CV, own words and the role's notes.** Nothing is invented to fill a gap.
  Source: [Drafting](../../applications.md#drafting), and the README's [Disclaimer](../../../README.md#disclaimer) ("what you send is your own statement").
- [ ] **A redraft starts from scratch and never reads an earlier version of the letter or CV.**
  Source: [Changing a draft](../../applications.md#changing-a-draft): "Every draft starts from scratch. An earlier draft for the role is never read". Until the new one is written it is still in the folder, so the checks are given the new pages alone (`check_docs.check`).
- [ ] **The letter follows [What goes in the letter](../../application-rules.md#what-goes-in-the-letter),** and the CV [What goes on the CV](../../application-rules.md#what-goes-on-the-cv).
  The CV gives full web addresses for every link, and any password a work sample needs. A letter always gives an address that a private value opens, with the value's name. No other private value is asked for: a home street must never be pushed into a letter. The CV states `right_to_work` in one line, with no nationality.
  Source: those sections.
- [ ] **The letter reads as connected prose, and joining facts claims nothing new.** No rule or check asks for short sentences, or for a set number of them in the letter as a whole. A rule may say how long one part is, such as two or three sentences.
  Source: [decision 0038](../decisions/0038-letters-as-connected-prose.md).
- [ ] **The letter never says what the person lacks, and never hints that they have it.** A gap is named only where [What the letter says about gaps](../../application-rules.md#what-the-letter-says-about-gaps) allows it. A limit on a piece of work stays.
  Source: that section, and [decision 0040](../decisions/0040-letters-that-make-the-case.md).
- [ ] **The letter asks nothing about location, remote work, visas or the office.** The check fails a question that surely asks. One that only holds such a word is a warning.
  Source: [How each check decides](../drafting.md#how-each-check-decides).

- [ ] **What the AI wrote reaches a page only through `safe_html.cleaned`, and a private value only as text.** A new element or attribute goes on its lists only if it cannot load, run, submit or move the page. Add hostile spellings of it to `tests/test_safe_html.py`.
  Source: [What a draft may hold](../drafting.md#what-a-draft-may-hold), and OWASP LLM05, in the [threat model](../threat-model.md#improper-output-handling-llm05).
- [ ] **The page a PDF is made from can be read by a screen reader.** It has a title, its language in `lang`, real headings and lists, and text in the order it is read. An image that says something has alt text.
  Source: WCAG 2.2, 1.3.1, 1.3.2, 2.4.2 and 3.1.1: "The default human language of each web page can be programmatically determined" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)); WCAG2ICT, on 2.4.2: a document "has a title that describes the name, topic, or purpose" ([WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/)).
- [ ] **A PDF is marked as PDF/UA only when its page is like those a checker passed.** After a change to a theme, print each one and run [veraPDF](https://verapdf.org/) on it. Only then does a new kind of element in a theme's pages go in `pdf_properties.TRIED`, which lists those that may be marked.
  Source: veraPDF's rules for PDF/UA-1, clause 5 for the mark and 7.18.5 for links ([veraPDF](https://github.com/veraPDF/veraPDF-validation-profiles/wiki/PDFUA-Part-1-rules)). A program checks only a part of the standard.

<a id="checking"></a>

## ✅ Checking

- [ ] **Every check listed in [What the checks look for](../../checks.md) still runs on every draft and on `./rolecrawl check`.** A new check gets a row there in the same change, and its whole rule in [How each check decides](../drafting.md#how-each-check-decides).
  Source: that section.
- [ ] **The claim check fails any number or tool missing from `Evidence.md` and the master CV.** A number found only in the role's `Ad` note fails on the CV and in a letter's sentence that says "I", "me" or "my". Elsewhere in a letter it is a warning. So is a tool's name that opens a letter's sentence as an ordinary word could (`also_words` in `data/tools.toml`). That one still fails when the advert names the tool or the sentence is about the writer. A short decimal such as "1,5" is a warning too, in a language that writes a comma there. Never loosen it to make a draft pass.
  Source: [How each check decides](../drafting.md#how-each-check-decides).
- [ ] **A statement against a limit fails only when code finds both quotations,** one in the draft and one in the evidence. Less than that is a warning. So is a count of years beside a skill, which code cannot be sure of. A true statement must never be blocked, as a failure costs the user a draft.
  Source: [What only a new draft is checked for](../drafting.md#what-only-a-new-draft-is-checked-for); Anthropic, "If it can't find a quote, it must retract the claim" ([Reduce hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations.md)).
- [ ] **`cv_pages` and `letter_pages` are the most pages a document may have.** Longer fails, shorter passes, and a last page that is nearly empty only warns.
  Source: [decision 0037](../decisions/0037-short-summaries-and-a-page-limit.md).
- [ ] **A page count that cannot be read fails the document,** and says so. It is never guessed.
  Source: project rule, because a guess could let a document that is too long pass.
- [ ] **A rule only one person needs is a setting (`claim_rules`, `doc_bans`, `writing_guides`), not code.**
  Source: [Rules for every application](../../applications.md#rules-for-every-application), and AGENTS.md's Never list.

<a id="testing-it"></a>

## 🧪 Testing it

- [ ] **Tests draft against the fictional user in `tests/config.toml` with `rolecrawl.llm` mocked.** No test sends a real CV anywhere.
  Source: project rule, AGENTS.md's Never list.
- [ ] **The page count is tested on real PDFs** in `tests/pdfs/`: one that Chromium printed, and one with object streams. A new shape of PDF gets a small file of its own there.
  Source: project rule, [decision 0012](../decisions/0012-linux-macos-and-windows.md).
