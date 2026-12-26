<!-- Diátaxis: explanation -->
# 0083. Guides that stand on their own

## 🚦 Status

Accepted, 2026-12-26.

## 🧩 Context

[Decision 0062](0062-guides-that-people-can-scan.md) made the guides short enough to scan. Following one from its first step to its last was still hard, because what a step needs was often on another page:

- **Places.** Five of the ten how-to guides that name `config.toml` never said where it is. Eight of the eleven that name the evidence or the master CV gave no folder. No page listed the files that belong to the reader.
- **Links.** The 19 how-to guides had 253 links to other pages, and 26 of their 206 numbered steps sent the reader away.
- **Commands.** Fourteen of them typed `./rolecrawl`, which works only in a clone. The README installs rolecrawl with uv, so a copied command failed.
- **Steps that nobody had written.** No page said how to open or fill in the master CV, an HTML file that every draft starts from.

Two rules caused most of it. "State each fact once" sent a fact to the page for its area, and the limit of 1,200 words kept it there.

Projects whose guides people praise, or that are installed as rolecrawl is, do otherwise:

- **Write the Docs** asks to "Accept (some) Repetition In Documentation" ([principles](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst)).
- **Home Assistant** tells its writers to "Keep that context close to the instruction" ([topic-based authoring](https://raw.githubusercontent.com/home-assistant/developers.home-assistant/master/docs/documenting/topic-based-authoring.md)).
- **Vue** warns that readers "end up exhausting their cognitive capacity link-hopping" ([writing guide](https://raw.githubusercontent.com/vuejs/docs/main/.github/contributing/writing-guide.md)).
- **Django's tutorial** gives a command that checks what it assumes, and says what the reader sees when it is missing ([tutorial, part 1](https://raw.githubusercontent.com/django/django/main/docs/intro/tutorial01.txt)). Then it lists every file that the first command made.
- **Syncthing** prints where its files are, with `syncthing paths` ([configuration](https://raw.githubusercontent.com/syncthing/docs/main/users/config.rst)).

We also looked at ASD-STE100 Simplified Technical English, a controlled language for maintenance manuals. It settles what a sentence may mean, and has little to say about where to put what a step needs.

## 🎯 Decision

**We will write each step so that it can be done from the page it is on.** It says where, then what to do, then what the reader sees when that matters. What a task needs stands right before its steps. [Steps that stand on their own](../documentation.md#steps-that-stand-on-their-own) has the rules.

**We will let a place, a need or a check be said again,** in the same words each time. A whole procedure is still written once and linked. A test holds the guides to the places.

**We will type `rolecrawl` in every page for users.** [From a clone](../../install.md#from-a-clone) says once what to type there. The pages for contributors keep `./rolecrawl`, as they are read in a clone.

**We will give the reader's own files a page,** [Your files](../../your-files.md), and what rolecrawl cannot do or nobody has tried [another](../../known-limits.md).

**We will use pictures where words are slow,** such as where to type on a screen. The text still says everything that a picture shows.

**We will keep the limits of decision 0062.** The room comes from moving rare cases out of the steps.

We rejected:

- **All of ASD-STE100.** Its rules would turn the explanations into rows of short sentences, which read badly. We take two for numbered steps: one instruction in a sentence, and one name for one thing.
- **Shared text that a tool copies into each page.** GitHub shows Markdown as it is, so this would need a build step. A test that compares the words does the same work.
- **A higher limit on words.** The guides that failed a new reader had the wrong words, and more of them would not have helped.

This is an Ask change, as it changes a convention. It was checked against the [documentation](../checklists/documentation.md), [contributing](../checklists/contributing.md) and [code](../checklists/code.md) checklists.

## 📈 Consequences

- A reader who installed rolecrawl can copy any command from a guide.
- A place that changes has to be changed in every guide that says it. The test names each one.
- Someone who works in a clone types `./rolecrawl` where a guide says `rolecrawl`.
- Pictures of the board and the notes have to be taken again when those change, which `scripts/board_picture.py` does.
- The evidence has a limit. The counts and a reading of the pages as a newcomer show what was missing. Only a person who tries the guides can show that they now work. The quarterly review asks for one.
- A user has nothing to do.
