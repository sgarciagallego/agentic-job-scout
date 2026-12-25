<!-- Diátaxis: tutorial -->
[Guides](README.md) › [Get started](README.md#get-started) · 10 minutes to do

# Try rolecrawl on made-up adverts

Run the demo, and look round what it leaves: the board, with four jobs, and a CV and a cover letter for one. It takes about 10 minutes, costs nothing, and never reads your own files.

You will see why each advert was kept or left out, what rolecrawl writes about a job, and how you tell it what you decided.

<a id="background"></a>
<a id="who-the-demo-is-about"></a>

## 💡 Who the demo is about

Robin Example is a made-up learning designer in Cork. The employers and their adverts are made up too, but the rules, the notes, the board and the checks are the real ones.

No AI is asked anything. What your AI assistant would answer was saved beforehand. [How it works](how-it-works.md) explains each step.

<a id="before-you-begin"></a>

## 📦 Before you begin

You need:

- **Linux, macOS or Windows,** with [uv](https://docs.astral.sh/uv/getting-started/installation/), which runs rolecrawl without installing it.
- **[Obsidian](https://obsidian.md) 1.14 or later,** which is free and shows the board.
- **Chrome or Chromium,** for the CV and the letter as PDFs. On macOS and Windows, Edge does too. Without one, they are web pages.

<a id="steps"></a>

## 👣 Steps

### 1. Run the demo

Type this in a terminal:

```sh
uvx rolecrawl demo
```

If you have pipx, `pipx run rolecrawl demo` does the same. In a clone, it is `./rolecrawl demo`.

After a few seconds, it has gone through five steps: read, filter, rate, track and draft. They start like this:

```
1. Read     8 adverts from 5 job boards
2. Filter   3 break a rule Robin set, so no AI reads them
            Cinderfold Outfitters: only open to people in the United States
            Pebblecross Hotels: pays at most €39,000, and Robin asks for €48,000
            Hexfen Simulations: needs Unity and C#, which Robin has never used
3. Rate     5 rated by an AI against what Robin has done
            High    Fennelbridge: Learning Designer
                    It turns a classroom induction into short lessons on a phone, and
                    Robin has done that for warehouse staff.
...
```

All it made is in one new folder in your home folder, `rolecrawl-demo`.

### 2. Open the board

1. In Obsidian, choose **Open folder as vault**, and pick `rolecrawl-demo` ([how vaults work](https://obsidian.md/help/manage-vaults)).
2. Click **Tracker** in the list of files.
3. Scroll right.

Three cards are in **Shortlisted**, and one is in **Ready to apply**. The first three columns are for adverts that you add yourself, so they are empty.

### 3. Read why a job was kept

In **Ready to apply**, click the title of the card: Fennelbridge, Learning Designer. The note speaks to Robin, so "you" in it is Robin.

- **At a glance** has the facts, with a rating for skills and one for values.
- **Why it fits** gives the reasons for both.
- **Where you fall short** says what Robin lacks: work in health or social care, which would only help.

### 4. Read the letter

1. At the top of the same note, click **Application**. Under **Documents**, open the cover letter.
2. Go back to the first note, and click **Preparation**. It sets what the employer wants most beside how strong Robin is there.
3. Look for one of the letter's numbers, such as 64%, in the note `Evidence` in the folder `About Robin`.

rolecrawl checked each number in this way before the card got to **Ready to apply**.

### 5. Read why the others were left out

Open the note in the folder `Runs`.

- **Kept out by your rules** names two jobs that a rule left out, each with its setting. One is `salary_floor`, the least pay Robin accepts.
- **Turned down by the AI** has the job that the AI rated Low, and why.

### 6. Move a card

Go back to **Tracker**. Drag Larkwater Ferries from **Shortlisted** into **To draft**, the next column, or [move it without dragging](daily-use.md#move-a-card-without-dragging).

Click its title, and `status` at the top says To draft. With your own details, that asks for a CV and a letter, which are there some minutes later. In the demo nothing is running, so the card only moves.

### 7. Clean up

Close the vault in Obsidian, then delete the folder `rolecrawl-demo`. rolecrawl wrote nothing anywhere else.

uv keeps a copy of rolecrawl, which `uv cache clean rolecrawl` deletes. The browser that made the PDFs may keep a few files where it always does.

<a id="summary"></a>

## 🏁 Summary

You saw a whole run. Of eight adverts, a rule left out three. The AI rated five, and four of those went on the board.

Robin would now read the CV and the letter, change them and send them. rolecrawl never applies for anyone.

<a id="next-steps"></a>

## 📚 Next steps

- **[Quick start](../README.md#quick-start):** set rolecrawl up for yourself. Your ratings depend on what you have done, and on [the AI you choose](choosing-an-ai.md).
- **[Configuration](configuration.md):** find every setting, and the rules that leave an advert out.
- **[How it works](how-it-works.md):** see what happens to an advert, and to your CV.

---

[All guides](README.md)
