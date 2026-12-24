<!-- Diátaxis: tutorial -->
# Try rolecrawl on sample adverts

In this tutorial you run rolecrawl's rules over 20 real adverts, as a made-up job seeker, without Claude and without touching your own files. It takes about 15 minutes.

By the end, you'll be able to:

- run the pipeline's rules on a set of adverts and read the result
- find out why an advert was dropped
- change a rule and see what it lets through

It's for anyone deciding whether rolecrawl suits them, before setting it up with their own details. You need to be comfortable typing commands in a terminal. The made-up job seeker is a frontend engineer in the UK. Your own settings can name another kind of software job and another country.

<a id="background"></a>

## 💡 Background

rolecrawl works in stages. It collects adverts, drops the ones that break your rules (the gate), has Claude review the rest, and adds the good ones to your tracker. [How the pipeline works](how-it-works.md) explains each stage.

This tutorial uses only the first two. Instead of downloading adverts, it reads 20 saved ones from `tests/golden.json`, the adverts the project's own tests use. Instead of your settings, it uses `tests/config.toml`: those of Alex Example, the made-up job seeker. The run stops after the gate, so Claude is never asked anything.

<a id="before-you-begin"></a>

## 📦 Before you begin

- Linux or macOS, with Python 3.12 or later and Git (`python3 --version`, `git --version`)
- On Windows, these steps need WSL, which gives you a Linux system. They are untested there. Without WSL, skip to the README's [quick start](../README.md#quick-start)
- A network connection for step 1 only

<a id="steps"></a>

## 👣 Steps

1. **Get the code.**

   ```sh
   git clone https://github.com/sgarciagallego/rolecrawl.git ~/Projects/rolecrawl
   cd ~/Projects/rolecrawl
   ```

   If you already have a clone, skip this step. In step 2, use its folder in place of `~/Projects/rolecrawl`.

2. **Make a practice home,** so nothing reads or writes your own files. Open a new terminal for this tutorial, and run:

   ```sh
   cd ~/Projects/rolecrawl
   practice="$(mktemp -d)"
   export HOME="$practice"
   unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_STATE_HOME XDG_CACHE_HOME ROLECRAWL_CONFIG ROLECRAWL_HOME
   mkdir -p ~/.config/rolecrawl
   cp tests/config.toml ~/.config/rolecrawl/
   ```

   From now on, `~` in this terminal is an empty temporary folder. Alex's settings are in it, where yours would be.

3. **Save the sample adverts** in the shape a run saves them:

   ```sh
   python3 -c 'import json, os; cases = json.load(open("tests/golden.json")); json.dump([c["job"] for c in cases], open(os.path.expanduser("~/sample-adverts.json"), "w"))'
   ```

4. **Run the rules over them.** `--from` reads the saved adverts instead of downloading, and `--no-review` stops before Claude:

   ```sh
   ./rolecrawl run --from ~/sample-adverts.json --no-review
   ```

   It says how many adverts passed the rules, then lists them, best match first. 14 of the 20 pass:

   ```
   Claude would review these 14, best match first:
     Match  Company                  Role                                                 Days open  Skills you lack
        14  micro1                   Software Engineer, Web & Marketing                          17
        14  Newsweek                 Frontend Software Engineer                                  25
        10  bjakcareer               Frontend Engineer (UK)                                       6
   ...
   ```

   "Match" goes up with each of Alex's `boost_keywords` an advert mentions. It goes down with each skill Alex lacks, and when the advert has been open for months. Your "Days open" figures are higher than these, because the adverts get older each day.

5. **See why the other six were dropped.** Every advert the gate drops is written to a discards file, with the rule that dropped it:

   ```sh
   grep -o '"rule": "[^"]*"' ~/.cache/rolecrawl/listings/*_discards.jsonl | sort | uniq -c
   ```

   ```
         2 "rule": "missing a must-mention word"
         1 "rule": "pay under floor"
         2 "rule": "remote elsewhere"
         1 "rule": "restricted elsewhere"
   ```

   The file has one advert on each line, with its company (`co`), title and link beside its rule. Under `matched` is the setting behind the rule, and what matched. Its folder is hidden, so print it from here:

   ```sh
   cat ~/.cache/rolecrawl/listings/*_discards.jsonl
   ```

   One advert states pay below Alex's `salary_floor` of 60,000 a year.

6. **Change a rule and run again.** Remove Alex's salary floor:

   ```sh
   sed -i.bak 's/^salary_floor = 60000/salary_floor = 0/' ~/.config/rolecrawl/config.toml
   ./rolecrawl run --from ~/sample-adverts.json --no-review
   ```

   `-i.bak` keeps the old file as `config.toml.bak`, and works with the `sed` of Linux and of macOS alike. This time 15 adverts pass: the one dropped for pay is back. Every rule works this way. You change a setting in `config.toml`, and the next run applies it.

7. **Clean up.** Delete the practice home, then close the terminal:

   ```sh
   rm -rf "$practice"
   ```

   Your own files were never touched.

<a id="summary"></a>

## 🏁 Summary

You ran rolecrawl's gate over real adverts as a fictional job seeker. You read which adverts passed and why the rest were dropped, then changed a setting and saw its effect. You do the same with your own settings: read the run note's "Check the rules" list, and adjust a rule when it drops a real fit.

<a id="next-steps"></a>

## 📚 Next steps

- [Quick start](../README.md#quick-start): set rolecrawl up with your own details and have Claude review real adverts.
- [Configuration](configuration.md): every setting, including the rules you tried here.
- [How the pipeline works](how-it-works.md): what happens after the gate.
