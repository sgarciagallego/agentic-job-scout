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
| The Log | The newest entry comes first, and long ones are shortened. Each is kept whole, folded under "Earlier research" |
| `website`, a new property | It gets [the company's own site](board-reference.md#the-companys-website), if the older notes link to it |
| A fact that the new notes lack | It stays in its note, folded under "Earlier research" |

The AI looks nothing up here. rolecrawl compares its answer with your notes, and refuses one with a link, a number or a date that they do not have.

[Role notes](board-reference.md#role-notes) lists the parts of each note.

<a id="move-them"></a>

## 📓 Move them

1. Let your vault sync, and close those notes in Obsidian.
2. Run `./rolecrawl init` in a terminal. On a server, run `docker compose run --rm rolecrawl init`.
3. Read how many roles there are, and how many calls they take: one for each, or two when an answer is refused.
4. Say yes to "Have the AI write them again now?". A role takes up to a minute.

You can stop between two roles with Ctrl+C, and run `init` again another day. The calls count towards [`max_calls_per_day`](configuration.md#how-the-ai-reviews).

**To move them without the AI,** say no, and then yes to the next question. That costs nothing. The notes keep their words under the new headings, so they are longer.

**Some roles stay as they are:** those in `Archive/`, and any that is being drafted or whose company is about to be researched again. `init` names each that it left for later, and says why.

<a id="put-the-older-notes-back"></a>

## 🔙 Put the older notes back

The notes from before are in [the bin](undo.md#the-bin) for 30 days. The newest lines of the role's Log name the folder.

1. In the bin, open the older `Index.md` in a text editor. Obsidian does not show that folder.
2. Give `status`, `motivation`, `dealbreaker` and `applied` the values that they have in the role's `Index` now. Another `status` would move the card.
3. Copy in what you have added to My notes since, and save it.
4. Move `Index`, `Company`, `Application` and `Preparation` out of the role's folder. Keep them until you are done.
5. Copy the older notes from the bin to where those were.

rolecrawl then reads the role as before. `init` offers to move it each time you run it, so say no.

---

[All guides](README.md)
