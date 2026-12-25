<!-- Diátaxis: how-to -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · 7 minutes to read

# Your CV in your own look

![The same CV in three themes, side by side. Clear has the name at the left, over a blue line. Classic has the name in the middle, and headings in small capitals between fine lines. Banner has the name in white on a dark green band across the top.](images/themes.png)

How to choose what your CV and cover letters look like: a theme, your colour, your font, a logo and the paper. Each is one line in `config.toml`, and you can leave them all out. For what each setting takes, see [How your CV and letter look](configuration.md#how-your-cv-and-letter-look).

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="before-you-begin"></a>

## 📦 Before you begin

You need a master CV: the file that `master_cv` names. `./rolecrawl init` makes one from a template, for you to fill in. Its first `<h2>` ends the header, so keep your contact details above it. The PDFs are printed by a browser ([Installing rolecrawl](install.md)).

Whether these settings reach your CV depends on the styles in that file:

| Your master CV has | It prints |
|---|---|
| No `<style>` block, as in a copy of the template that `init` makes | In a theme: `clear`, until you pick another |
| The styles that the template came with up to version 5.14.0, unchanged | As it always did, until you set one of these settings. Then it prints in the theme |
| Styles that you wrote or changed | In your styles, always. See [Write your own CSS](#write-your-own-css) |

A setting takes effect in the next draft. A draft that you have already keeps the look it was made with.

<a id="see-how-it-looks"></a>

## 👀 See how it looks

```sh
./rolecrawl preview
```

This prints your whole master CV, and a sample letter below your own name and contact details. It opens both PDFs, and says where they are. It asks no AI, uses no network and changes nothing of yours.

It works before you have set anything up. Until your master CV is filled in, you see an invented person's CV instead, in the look that your settings give.

| To | Run |
|---|---|
| See your CV in every theme | `./rolecrawl preview --all` |
| Try one theme without saving it | `./rolecrawl preview --theme banner` |
| See each change as you save it | `./rolecrawl preview --watch` |

With `--watch`, leave it running while you change your settings, your master CV or its images and fonts. Each time you save, the PDFs are printed again. If your PDF viewer does not show the new one by itself, open it again there.

Your whole master CV may take more pages than a tailored CV, which is chosen from it. A `!` marks what a draft would warn you about too. A `•` marks something that is not wrong, and that you may not expect.

In the container, run `docker compose run --rm rolecrawl preview`. The PDFs are then in `data/cache/rolecrawl/preview/`, beside `compose.yaml` on the server.

<a id="pick-a-theme"></a>

## 🎨 Pick a theme

1. Compare them on your own CV with `./rolecrawl preview --all`.
2. Open `config.toml` ([where it is](reference.md#where-your-files-live)), and set the one you like:

   ```toml
   theme = "classic"
   ```

3. If the text feels small or crowded, change its size or its spacing:

   ```toml
   text_size = 11
   spacing = "roomy"
   ```

A theme shapes your CV and your letters alike. Each has one column and real headings, so that a program can read it. Many employers have one put your CV into a form. The PDFs of all three were read by four programs, which gave each word back in the right order.

A CV or letter that runs a few lines over its limit of pages is set a little tighter ([When a document runs over](application-rules.md#when-a-document-runs-over)).

<a id="set-your-colour"></a>

## 🌈 Set your colour

Give the colour as `#` and six digits, as design programs and colour pickers show it:

```toml
accent = "#1F5673"
```

It is used for headings and lines, and for the band in `banner`. A pale colour is hard to read as text. So it stays as it is for lines and the band, and headings get the same colour made darker. `preview` says when that happens. In `banner`, the words on the band are white or black, whichever can be read.

<a id="use-your-font"></a>

## 🔤 Use your font

rolecrawl comes with two fonts, Public Sans and Newsreader, and either can be used with any theme. To use another:

1. Download it. [Google Fonts](https://fonts.google.com) has many that are free, in a zip file.
2. Make a folder called `fonts` beside your master CV, and put the font's files in it. Regular, bold and italic are enough. When there is a `static` folder in the zip, take the files from there.
3. Name the font in `config.toml`, as its maker writes it:

   ```toml
   heading_font = "Lora"
   body_font = "Lora"
   ```

A font that is installed on your computer works by its name alone. It is not on your other computers or on a server, though, so another is printed there in its place. The draft warns you when that happens.

A `.woff2` file is known by its file's name, so keep it as it was: `Lora-Bold.woff2`. Other files are known by the name inside them.

A font's licence can forbid you to put it in a document. A draft warns you when a `.ttf`, `.otf` or `.woff` file says so itself. It cannot read that in a `.woff2` file, so look at the licence there.

<a id="add-a-logo-or-a-photo"></a>

## 📷 Add a logo or a photo

1. Put the image in the same folder as your master CV. It can be an SVG, PNG, JPEG or WebP file.
2. Name it in `config.toml`:

   ```toml
   logo = "logo.svg"
   ```

`photo` works in the same way. Think twice about one in some countries. [Canada's Job Bank](https://www.jobbank.gc.ca/findajob/resources/write-good-resume) advises against it. In the United States, [employers are told not to ask for one](https://www.eeoc.gov/prohibited-employment-policiespractices). A draft warns you when you have set one and your `country` is either of the two.

A phone writes into a photo where it was taken, which may be your home. That is left out of your PDFs, with everything else that a camera or a program wrote there. Your own file stays as it is.

A document keeps the images it was made with, even when you edit it after you have set others. So leave the old files where they are.

<a id="change-the-paper"></a>

## 📄 Change the paper

You get US Letter when your `country` is the United States or Canada, and A4 anywhere else. To choose it yourself:

```toml
paper = "letter"
```

The other value is `A4`.

<a id="choose-what-stands-above-a-letter"></a>

## 💌 Choose what stands above a letter

A letter in a theme has the date and the company's name above its greeting, and your full name at its end. To leave one out, or to add the job's title, list the parts you want:

```toml
letter_parts = ["date", "company", "subject"]
```

An empty list, `[]`, leaves them all out. These lines come from your settings and the advert, and the AI does not write them. The date is the day the letter was drafted. When you check a letter that is three days old or more, a warning reminds you to change it in its HTML.

<a id="write-your-own-css"></a>

## 🔧 Write your own CSS

A `<style>` block in the head of your master CV always wins over a theme. It is best to keep a copy of the file before you start.

1. Add the block above `</head>`:

   ```html
   <style>
     @page { size: A4; margin: 18mm; }
     body { font: 10.5pt/1.45 var(--body); }
     h2 { font-family: var(--heading); color: var(--accent-text); }
   </style>
   ```

2. Set `accent`, `heading_font` or `body_font` if you want to use them there. Your styles get them as the CSS variables below.

| Variable | Is |
|---|---|
| `--accent` | `accent`, as you gave it |
| `--accent-text` | The same colour, dark enough to read as text on white |
| `--on-accent` | White or black, whichever can be read on `accent` |
| `--heading`, `--body` | The fonts, each with others to fall back on |

`logo`, `photo` and `letter_parts` work with your own styles too. `theme`, `text_size`, `spacing` and `paper` do nothing then. `preview` and the draft name any that you have set.

What a master CV can load, and what a program can read back, have rules of their own. See [Its fonts, images and layout](#its-fonts-images-and-layout) and [What a program reads](application-rules.md#what-a-program-reads).

To go back to a theme, delete the `<style>` block. `./rolecrawl preview --all` shows how your CV would look without it.

### Its fonts, images and layout

A master CV without styles takes its look from your settings, and you need nothing from this section. `./rolecrawl preview` shows either, and names what did not load. One with a `<style>` block keeps its own. A PDF is printed without the internet, from your master CV's own folder. So this is what your master CV can use:

| For | Do this | Not used |
|---|---|---|
| A font | Put its files in `fonts/` beside your master CV, and load them with `@font-face`. A font that is installed on the computer works too, by its name alone. It then prints as another font on a computer without it | A link to Google Fonts or another site, and an `@import` |
| An image, such as a logo | Put the file beside your master CV and name it: `<img src="logo.svg" alt="">` | An image on a website, and a path that starts at the top of your disk, such as `/home/you/logo.svg` |
| Styles | Write them in a `<style>` block in the page | A separate `.css` file |
| The layout | One column. Each tailored CV replaces everything from the first `<h2>` | A side column that opens above the first `<h2>`, as the whole CV would print inside it |

This loads a font, with its files in the `fonts` folder:

```html
<style>
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Regular.woff2"); font-weight: 400; }
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Bold.woff2"); font-weight: 700; }
  body { font-family: "Lora", serif; }
</style>
```

Every draft prints your master CV first, before the AI is asked for anything. What did not load is then named in the log, or in the terminal when you typed `draft`. It is named again under "to reread" when the documents are checked. The draft goes on, as only the look is affected. Two things stop it. One is a `logo` or a `photo` in your settings that is not there. The other is a side column that takes your master CV over `cv_pages`, when it would keep to them without that column. Where the column adds pages in any other way, a tailored CV may still fit, so that is a warning.

---

**Next:** [Configuration](configuration.md) · [All guides](README.md)
