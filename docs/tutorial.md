<!-- Diátaxis: tutorial -->
[Guides](README.md) › [Get started](README.md#get-started) · 10 minutes to do

# Try rolecrawl on made-up adverts

In this tutorial you run rolecrawl's demo and look round what it leaves. That is the board, with four jobs on it, and a CV and a cover letter for one of them. It takes about 10 minutes and costs nothing.

By the end, you'll be able to:

- say why each advert was kept or left out
- read what rolecrawl writes about a job
- move a card, which is how you tell rolecrawl what you decided

It's for anyone deciding whether rolecrawl suits them, before setting it up with their own details. The demo needs no setup, and never reads your own files.

<a id="background"></a>

## 💡 Background

rolecrawl works in stages. It collects adverts and leaves out the ones that break your rules. An AI rates the rest, and the good ones go on the board, which you open in Obsidian. When you pick one, the AI writes a CV and a letter for it. [How the pipeline works](how-it-works.md) explains each stage.

The demo takes Robin Example, a made-up learning designer in Cork, through all of them. The rules, the notes, the board and the checks are the real ones. What an AI would answer was saved beforehand, so none is asked. The employers and their adverts are made up too.

<a id="before-you-begin"></a>

## 📦 Before you begin

- Linux, macOS or Windows, with [uv](https://docs.astral.sh/uv/getting-started/installation/). It runs rolecrawl without installing it
- [Obsidian](https://obsidian.md) 1.14 or later, which is free, to see the board
- Optional: Chrome or Chromium, or Edge on macOS and Windows. With one of them, the CV and the letter are PDFs. Without, they are web pages

<a id="steps"></a>

## 👣 Steps

1. **Run the demo.** Type this in a terminal:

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

   All it made is in one new folder, `rolecrawl-demo`, in your home folder.

2. **Open the board.** In Obsidian, [open the folder as a vault](https://obsidian.md/help/manage-vaults): choose **Open folder as vault**, and pick `rolecrawl-demo`. Then click **Tracker** in the list of files.

   The first three columns are for adverts that you add yourself, so they are empty. Scroll right. Three cards are in **Shortlisted**, and one is in **Ready to apply**.

3. **Read why a job was kept.** In **Ready to apply**, click the card's title: Fennelbridge, Learning Designer. Scroll down past the properties to **Fit**.

   It gives a rating for Robin's skills and one for Robin's values, each with its reason. **Gap** says what Robin lacks: work in health or social care.

4. **Read the letter.** At the top of the same note, click **Application**. The first table sets what the employer wants most beside what Robin has done.

   Scroll down to **Documents**, and open the cover letter. Then look for one of its numbers, such as 64%, in the note `Evidence` in the folder `About Robin`. rolecrawl checked each number in this way before the card reached **Ready to apply**.

5. **Read why the others were left out.** Open the note in the folder `Runs`.

   **Check the rules** names two jobs with titles like the ones Robin looks for, and the setting that left each one out. For Pebblecross Hotels it is `salary_floor`, the least pay Robin accepts. **Reviewed but left out** has the job the AI rated Low.

6. **Move a card.** Go back to **Tracker**. Drag Larkwater Ferries from **Shortlisted** to **To draft**, the next column. You can also [move it without dragging](applications.md#move-a-card-without-dragging).

   Click its title. At the top, `status` says To draft. With your own details, that asks for a CV and a letter, and they are there a few minutes later. In the demo nothing is running, so the card only moves.

7. **Clean up.** Close the vault in Obsidian, then delete the folder `rolecrawl-demo`. rolecrawl wrote nothing anywhere else.

   The programs that ran it may have. uv keeps a copy of rolecrawl in its cache, which `uv cache clean rolecrawl` deletes. The browser that made the PDFs may keep a few files where it always does.

<a id="summary"></a>

## 🏁 Summary

You saw a whole run. Of eight adverts, a rule left out three. The AI rated five, and four of those went on the board. You read why, and moved a card to ask for a CV and a letter.

Robin would now read the CV and the letter, change them and send them. rolecrawl never applies for anyone.

<a id="next-steps"></a>

## 📚 Next steps

- [Quick start](../README.md#quick-start): set rolecrawl up with your own details. Your ratings will depend on what you have done, and on the AI that reads it.
- [Configuration](configuration.md): every setting, with the rules that leave an advert out.
- [How the pipeline works](how-it-works.md): each stage in full.

---

**Next:** [Choosing an AI](choosing-an-ai.md) · [All guides](README.md)
