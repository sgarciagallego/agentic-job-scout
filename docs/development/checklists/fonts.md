<!-- Diátaxis: reference -->
# Checklist: fonts

Use this for a change to a font that ships with rolecrawl (`templates/fonts/`), or to how one is made (`scripts/cut_fonts.py`). Use it too for a change to how someone's own font files are read (`typefaces.py`). The sources are listed in [Sources](../sources.md#code-files-and-releases).

<a id="a-font-that-ships"></a>

## 📦 A font that ships

- [ ] **Its licence lets anyone ship it, cut it down and print it into a PDF.** The licence's own file stands beside the font.
  Source: SIL Open Font License, condition 2: a copy may be bundled with software "provided that each copy contains the above copyright notice and this license" ([OFL](https://openfontlicense.org/documents/OFL.txt)).
- [ ] **It reserves no name, or its copy here has another name.** Cutting a font down makes a changed version of it.
  Source: OFL FAQ, 2.6: "Removing any parts of the font when delivering a webfont to a browser, including unused glyphs and smart font code, is considered modification" ([OFL FAQ](https://openfontlicense.org/documents/OFL-FAQ.txt)).
- [ ] **`scripts/cut_fonts.py` makes the same file again,** from an address with a commit in it and a SHA-256.
  Source: project rule, so that anyone can check what ships.
- [ ] **It is a WOFF2 file with one weight in it.** A browser prints a variable font in an old format, which some programs show less sharply.
  Source: WOFF 2.0 is a W3C Recommendation, "suitable for use with CSS @font-face rules" ([W3C](https://www.w3.org/TR/WOFF2/)). One weight is a project rule, [decision 0055](../decisions/0055-the-look-of-a-cv-from-settings.md).
- [ ] **It has each letter of the languages that `data/places.toml` writes dates in,** with their accents, and the currency signs.
  Source: project rule, because a letter it lacks is printed in another font.
- [ ] **The package's licence names it,** in `pyproject.toml` and in the README's [Licence](../../../README.md#licence).
  Source: project rule, [decision 0024](../decisions/0024-what-the-container-may-do-and-how-licences-are-stated.md).

<a id="a-font-of-someones-own"></a>

## 🔤 A font of someone's own

- [ ] **A damaged or strange file is passed over, never a crash.** Any file can be in a `fonts` folder.
  Source: project rule, because a print must not depend on what else is in that folder.
- [ ] **A TrueType, OpenType or WOFF file that a document may not carry is named.** The field `fsType` says so in its lowest four bits, and only the value 2 forbids it. A WOFF2 file is packed with Brotli, which Python's standard library cannot open, so nothing is said of one.
  Source: OpenType, OS/2: "the font must not be modified, embedded or exchanged in any manner without first obtaining explicit permission of the legal owner" ([Microsoft](https://learn.microsoft.com/en-us/typography/opentype/spec/os2)).
- [ ] **A font of the person's own is never copied out of their folder,** apart from into the PDFs printed for them.
  Source: project rule, because many licences allow no more.

<a id="testing-it"></a>

## 🧪 Testing it

- [ ] **Each theme's PDF still reads back,** and is printed in the font that its theme names. Look at a printed page as well, at full size.
  Source: project rule, [What a program reads](../../application-rules.md#what-a-program-reads).
- [ ] **A test makes the font files it needs.** Nobody's own fonts are read or committed.
  Source: project rule, AGENTS.md's Never list.
