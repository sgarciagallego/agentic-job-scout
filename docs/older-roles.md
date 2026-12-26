<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · 2 minutes to read

# Give older roles the same headings

Every new role has the same parts in the same order, so you learn where to look. Roles from an older version have other headings. They work as they are, and you can move them when you like.

> [!NOTE]
> Commands here start with `./rolecrawl`, as in a clone. If you installed rolecrawl with uv or pipx, type `rolecrawl`.

<a id="what-changes-in-a-role"></a>

## 🔎 What changes in a role

| In an older role | What happens |
|---|---|
| `Index` and `Company` | The AI writes them again, from what they say and nothing else |
| `Application` | Its parts move word for word, most of them to the new `Preparation` |
| My notes, properties, ticks, your documents | They stay as they are |
| A section that you added | It stays. If a new one has its name, yours is folded and the new one says so |
| The Log | The newest entry comes first, and long ones are shortened |
| `website`, a new property | It gets [the company's own site](board-reference.md#the-companys-website), if the older notes link to it |

**Nothing you had is lost.** The whole older text stays, word for word, folded under "Earlier research" at the end of its note. What moved to `Preparation` is there instead.

[Role notes](board-reference.md#role-notes) lists the parts of each note.

<a id="what-the-ai-gets"></a>

## 🤖 What the AI gets

The AI is the one that reviews your adverts. It looks nothing up here.

- **It gets** the company, the job title, and what `Index` and `Company` say of the job, your fit and the employer.
- **Of you it gets** your first name, your [`candidate`](configuration.md#about-you) line and your language.
- **It never gets** My notes, your documents, a section you added or a line with a tick box.
- **It may get** a line of yours in a section of rolecrawl's, when nothing shows whose it is.

Versions before 5.10.0 kept no record of what they wrote in `Company`, so any line there may be sent.

### What rolecrawl refuses

rolecrawl compares the answer with those notes. It refuses one that:

- has a link, a number or a date that they do not have
- names no gap when they name one
- leaves out a doubt, such as "not confirmed", or a "not"

It compares words, not what they mean. So check the older text before you rely on a fact.

<a id="move-them"></a>

## 📓 Move them

1. Let your vault sync, and close those notes in Obsidian.
2. Run `./rolecrawl init` in a terminal. On a server, run `docker compose run --rm rolecrawl init`.
3. Read how many roles there are, and how many calls they take: one for each, or two when an answer is refused.
4. Say yes to "Have the AI write them again now?". A role takes up to a minute.

You can stop between two roles with Ctrl+C, and run `init` again another day. The calls count towards [`max_calls_per_day`](configuration.md#how-the-ai-reviews).

**To move them without the AI,** say no, and then yes to the next question. That costs nothing. The notes keep their words under the new headings, so they are longer.

### Roles that keep their older notes

- **The AI's answer was refused twice.** `init` counts these and offers to move them without the AI. After a no, the next `init` asks again.
- **The role is being drafted,** or its company is about to be researched again. `init` names it and says why. Run it again later.
- **The role is in `Archive/`.** It is never moved.

<a id="put-the-older-notes-back"></a>

## 🔙 Put the older notes back

The notes from before are in [the bin](undo.md#the-bin) for 30 days. The newest lines of the role's Log name the folder.

1. In the bin, open the older `Index.md` in a text editor, as Obsidian does not show that folder.
2. Give `status`, `motivation`, `dealbreaker` and `applied` the values of the role's `Index` now. Another `status` would move the card.
3. Copy in what you have added since, such as words in My notes, ticks and other properties. Save it.
4. Copy new lines of the Log into the older `Application.md`, and save it.
5. Move `Index`, `Company`, `Application` and `Preparation` out of the role's folder. Keep them until you are done.
6. Copy the older notes from the bin to where those were.

rolecrawl then reads the role as before. Say no when `init` offers to move it.

---

[All guides](README.md)
