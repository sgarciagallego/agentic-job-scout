<!-- Diátaxis: how-to -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# Moving a card back, and the bin

Move a card back on the board, and what rolecrawl made for it goes to a bin. It waits there for 30 days, so you can take it out again. What you typed stays, and so do the documents of a role you applied for.

<a id="moving-a-card-back"></a>
<a id="move-a-card-back"></a>

## 🔙 Move a card back

| You move a card | What happens |
|---|---|
| From Ready to apply or Draft failed into Shortlisted | Its CV and cover letter go to the bin |
| From Shortlisted into **To add** | Its company is researched again, and the old research goes to the bin |
| From Ready to apply or Draft failed into **To add** | Both |

The watcher does it once the card has been there for a minute, so you have time to undo a slip. `rolecrawl schedule` starts the watcher. The Log in the role's `Application` note says what was done, where the files are, and when they go.

If you only want another draft, move the card into **To draft** instead ([Have it written again](applications.md#changing-a-draft)).

### Research a company again

A card you move into **To add**, from any column, has its advert read and its company researched again. That is one call to the AI, and the next draft researches it in depth again. The card is in Adding meanwhile, and then in Shortlisted.

If the advert has closed or its page cannot be read, the old research stays, and the Log and an alert say why.

### What stays when you move a card back

- **What you typed:** "My notes", `motivation`, and any section or file of your own.
- **The ratings, the pay and the summary,** as you may have corrected them. The Log says when new research rates the company differently.
- **The documents of a role you applied for,** or may have.
- **A draft you changed after you moved its card,** or that was still being written. One you changed before goes, with your changes.
- **Research you changed.** It is folded under "Earlier research" in the same note, and no draft reads it.
- **The advert,** when you wrote in its `Ad` note or may have applied. Otherwise the note gets the text as it reads now.

### When a card moves back and nothing goes

A sync tool or an old copy of a note can move a card too. So documents go only when rolecrawl is certain that you moved the card, with the watcher running at the time. The Log says when it was not certain.

To have the documents taken away after all, with the watcher running:

1. Move the card to Ready to apply.
2. Wait ten seconds.
3. Move it back to Shortlisted.

For research, move the card into **To add** once more. [How the watcher tells](development/board-and-watcher.md#how-the-watcher-tells-that-you-moved-a-card-back) has every rule.

<a id="the-bin"></a>

## 🚮 The bin

Your files wait in a folder called `.bin`, and are deleted for good after 30 days. It is in the tracker's folder, `Notes/Job search/` unless you chose another, or in `documents_dir` when you have set that. These go there:

- **An earlier draft,** once the AI has written both new documents. If the new draft stops before that, the earlier one stays.
- **What a card you moved back had made for it.**
- **A card you [added from the board](add-an-advert.md#from-the-board),** a minute after its role is there.
- **Research that a newer one replaced,** as copies of the notes it was in.
- **An older role's notes,** once `init` has [given them the headings of new ones](older-roles.md).
- **Drafts that an older version set aside,** if you say yes when `init` offers it.

### Putting something back

1. In your file manager, open the folder that the Log names. To see `.bin`, press `Ctrl`+`H` on Linux, or `Cmd`+`Shift`+`.` on macOS.
2. If the role's folder has newer files with the same names, move those somewhere else.
3. Move the files you want to the role's folder. `About this.txt`, beside them, says where each one goes.

Notes go in the role's folder in `Roles/`. A CV and a letter go in the one in `documents_dir`, when you have set that.

<details>
<summary>What does the bin look like inside?</summary>

It has a folder for each role, and one in that for each time something was taken away:

```text
.bin/
  Acme, Frontend Engineer - UK/
    2026-12-23-181000 Card you added/
      About this.txt
      Acme.md
    2026-12-23-193500 CV and cover letter/
      About this.txt
      Alex Example - Acme.html
      Alex Example - Acme.pdf
      Alex Example - Cover letter (Acme).html
      Alex Example - Cover letter (Acme).pdf
    2026-12-23-201500 Research/
      About this.txt
      Application.md
      Company.md
```

A card you added goes back in `Roles/` itself, beside the role folders, and stays there.

</details>

### Keeping something longer, or deleting it sooner

Two of these are a setting in `config.toml`, in `~/.config/rolecrawl/`, or `%APPDATA%\rolecrawl\` on Windows ([how to open it](your-files.md#open-your-settings)).

| You want | Do this |
|---|---|
| To keep one thing for good | Move it out of the bin, or rename its folder there |
| To delete something at once | Delete its folder. To empty the whole bin, delete `.bin` |
| To change how long things wait | Set [`keep_binned_days`](configuration.md#housekeeping) |
| To stop the bin emptying itself | Set `keep_binned_days = 0` |

A new number counts for what is in the bin already, though `About this.txt` still gives the old date.

### What is deleted, and what never is

rolecrawl deletes only what it moved to the bin itself. It looks once a day, and a file that you edit in the bin goes too.

**The documents of a role you applied for never go to the bin,** as the employer may have them. When you have such a role drafted again, they move to `Earlier documents`, beside the new ones. rolecrawl takes a role as one you applied for when any of these is true:

- `applied` in its `Index` has a date
- its card is in Applied, Interviewing, Offer or Rejected, or the watcher has seen it there
- `rolecrawl restore` brought it back from `Archive/`, or a role with the same folder name is there

#### Type the date yourself

Do that in `applied` when no watcher runs, or when you move the card on a device that is offline. rolecrawl may never see such a move.

#### Your other files

Files of your own stay too, such as a short CV beside the draft. A draft that you edited goes, with your changes.

### If you did not apply after all

Move the card back and clear `applied`. Then delete `.applied`, a small hidden file beside the role's documents or its notes.

---

[All guides](README.md)
