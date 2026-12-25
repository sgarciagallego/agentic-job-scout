<!-- Diátaxis: how-to -->
[Guides](README.md) › [Make it yours](README.md#make-it-yours) · 3 minutes to read

# Your own CSS

For when no [theme](your-cv.md) will do, and you know CSS. A `<style>` block in the head of your master CV always wins over a theme, for your CV and your letters.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="write-your-own-css"></a>

## 🔧 Write your own CSS

1. Keep a copy of your master CV.
2. Add a block like this above `</head>`. For US Letter, write `size: letter`:

   ```html
   <style>
     @page { size: A4; margin: 18mm; }
     body { font: 10.5pt/1.45 var(--body); }
     h2 { font-family: var(--heading); color: var(--accent-text); }
   </style>
   ```

3. See how it prints:

   ```sh
   ./rolecrawl preview
   ```

To go back to a theme, delete the block. `./rolecrawl preview --all` shows how that would look before you do.

<a id="use-your-settings-in-it"></a>

## 🎨 Use your settings in it

`accent`, `heading_font` and `body_font` reach your styles as CSS variables:

| Variable | Is |
|---|---|
| `--accent` | `accent`, as you gave it |
| `--accent-text` | The same colour, dark enough to read as text on white |
| `--on-accent` | White or black, whichever can be read on `accent` |
| `--heading`, `--body` | The fonts, each with others to fall back on |

`logo`, `photo` and `letter_parts` work too. `theme`, `text_size`, `spacing` and `paper` do nothing, and `preview` names any of them that you have set.

<a id="its-fonts-images-and-layout"></a>

## 📐 Its fonts, images and layout

A PDF is printed without the internet, from the folder of your master CV:

| For | Do this | Not used |
|---|---|---|
| A font | Put its files in `fonts/` there, and load them with `@font-face` | A link to Google Fonts, or an `@import` |
| An image | Put the file there: `<img src="logo.svg" alt="">` | One on a website, or a path from the top of your disk |
| Styles | Write them in the `<style>` block | A separate `.css` file |
| The layout | Keep to one column | A side column that opens above the first `<h2>` |

This loads a font:

```html
<style>
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Regular.woff2"); font-weight: 400; }
  @font-face { font-family: "Lora"; src: url("fonts/Lora-Bold.woff2"); font-weight: 700; }
  body { font-family: "Lora", serif; }
</style>
```

A font that is installed on your computer works by its name alone. A computer without it prints another.

### Why a side column does not work

Each draft replaces everything from the first `<h2>` on. A box that opens above it stays open, so the whole CV would print inside that column. [What a program reads](checks.md#what-a-program-reads) has the other styles to keep away from.

<a id="when-something-does-not-load"></a>

## 🚧 When something does not load

A draft prints your master CV first, before the AI is asked for anything. What did not load is named in the terminal or the log, and again in the role's Log. The draft goes on, as only the look is affected.

Two things stop it: a `logo` or `photo` in your settings that is not there, or a side column that takes your CV over `cv_pages`.

---

**Next:** [What the checks look for](checks.md) · [All guides](README.md)
