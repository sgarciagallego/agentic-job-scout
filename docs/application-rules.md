<!-- Diátaxis: reference -->
[Guides](README.md) › [Every day](README.md#every-day) · 6 minutes to read

# The rules for CVs and cover letters

What a drafted letter and CV hold, and what they never say. [Drafting and checking an application](applications.md) has the steps.

You can change this in [your own copy of the prompts](customising.md), except for what is checked.

<a id="what-goes-in-the-letter"></a>

## 💌 What goes in the letter

The letter makes the case for meeting you, in this order:

1. **Greeting:** the hiring manager by name when the advert gives one, otherwise the team, as formal as the company is.
2. **The case in brief:** who you are at work, the role you want, and the strongest thing you bring to it.
3. **The lead proof,** the longest paragraph: the one piece of your work closest to the main problem of the job.
4. **A second proof,** shorter, that shows a different strength, and a third only if it adds another. Together they answer what the employer wants most.
5. **Why this company,** in two or three calm sentences. It comes before the lead proof when it is the stronger point.
6. **Close:** the part of the job you would like to do, a wish to talk, where to see your work, and thanks.

### How long it is, and how it reads

- **One page,** in three to five short paragraphs. It has at most 330 words for each page you allow, and about 265 is better.
- **Each sentence picks up from the one before.** Joining two facts never claims more than your evidence does.
- **Your work is told by your role and what changed,** with your skills in the advert's own words.
- **It makes no promises,** and no guess at what the company needs.
- **It leaves out what sounds like AI:** a third item to round off a list, corrections of nobody, lines that sum up.

### What it says about you

- **Your years** are those in your field, never in a tool, and only if your evidence gives them.
- **Your latest job** is named for the work. "For the last two years" would make a longer career look that short.
- **If you are new to the field,** it says what you do now or have just finished, and counts no years.
- **Your name** stands above the text, never in it. A colleague is named only if your notes for the role ask.
- **A small liking of yours is welcome,** or one belief about the people the work is for.

### Why this company

Your own reason comes first, from [`motivation`](applications.md#say-why-you-want-the-job) or "My notes". Otherwise the letter sets one fact about the product, or the team's problem, beside what is close to it in your work or interests.

It never claims a feeling you did not give, praises the company or repeats its site. A value stands only beside the fact that shows it, as on its own it fits any company. If no reason holds up, the letter leaves it out.

<a id="what-the-letter-says-about-gaps"></a>

### What the letter says about gaps

The letter never says what you lack, and never hints that you have it:

| The employer wants | The letter |
|---|---|
| Something you have done | Answers it with that work |
| Something you lack, with real work near it | Gives that work as what it was: "I trained two apprentices" for "has led a crew" |
| Something you lack, with nothing near it | Leaves it out |

It names a gap only when the advert or "My notes" asks, or the law requires what is missing, such as a licence. A limit on your work, such as "it isn't in use yet", stays.

What was left out is in the role's `Preparation` note, where "If they ask about a gap" has an honest answer to have ready for each. Location, remote work, visas and the office never go in a letter either. Those are under "Questions to ask them", for the interview.

<a id="what-goes-on-the-cv"></a>

## 📄 What goes on the CV

A draft chooses from your master CV and puts it in order. It adds nothing that is neither there nor in `Evidence.md`:

- **The summary** is written again for this job, in two to four lines: who you are, what fits best, and one piece of proof.
- **The length** follows your master CV, up to `cv_pages`. A long one is cut to fit, and a short one stays short.
- **In each role,** the lines that answer this job come first. Those of no use to it are cut.
- **The sections, their order, the dates and the job titles** stay as they are.

### What you put there yourself

Your contact details are copied as they stand, so give these in your master CV:

- **Every link as a full address,** such as `github.com/you`. On paper, the text is all that is left of a link.
- **The password that your work samples need,** so that a CV passed on alone still opens them.
- **Your right to work,** in one line, without your nationality. If the application form asks, answer it there too.

<a id="the-limits-your-evidence-gives"></a>

## 🎯 The limits your evidence gives

Both documents keep to what `Evidence.md` says of a piece of work, even where your master CV passes over it:

| Your evidence says | The draft |
|---|---|
| It is not in use yet, or waits for approval | Says it was built or written, never that people use it |
| Others did it with you, or you did part of it | Says what your part was |
| A figure is an estimate, or something else may have caused it | Says so, or leaves the figure out |
| Two projects are alike, with different facts | Takes each fact from the project it belongs to |
| One skill has fewer years than your career | Gives the total as years in your field, and a skill its own count only if you gave one |
| The work was through an agency or on contract | Says so, and never reads as if the client employed you |

Write each limit in the same bullet as the work. If one no longer holds, "My notes" in the role's `Index` can say so, and counts first. Then correct `Evidence.md` too.

<a id="what-a-draft-may-hold"></a>

## 🔒 What a draft may hold

An advert is written by a stranger, who could try to get something harmful into your CV. So scripts, forms and anything from another site are taken out, even when you add them yourself.

Text, tables, simple icons, links and your own images stay, as does most of what your master CV already has.

### Keep a password out of your files

1. Name a file in `secrets_file` in `config.toml`, and write the value in it: `password = "..."`.
2. In your master CV, write `<span class="todo">[password]</span>` where the value belongs. In that form, a draft fails if the value is missing or misspelt.

The PDF then gets the value and the HTML never does, whatever word in lower case you take as its name. [Private values](checks.md#private-values) says where it may stand.

<a id="what-the-checks-test"></a>
<a id="what-only-a-new-draft-is-checked-for"></a>
<a id="a-reason-that-would-fit-another-company"></a>
<a id="what-a-pdf-says-of-itself"></a>
<a id="where-the-text-comes-from"></a>
<a id="what-is-checked"></a>

## ✅ What is checked

Every draft is checked, also after you edit it. A new one that fails is written again, up to three times in all. Your own edit never is, so correct it and save it again.

A warning is only listed under "Reread before you send", in the role's `Application` note.

| What | Its checks |
|---|---|
| <a id="when-a-document-runs-over"></a>The number of pages, the fonts and the images | [Pages and printing](checks.md#pages-and-printing) |
| Passwords and other `[name]` values | [Private values](checks.md#private-values) |
| Questions about the office, your right to work, and words you banned | [Words](checks.md#words) |
| <a id="the-claim-check"></a>Numbers, tools and years that your evidence does not have | [The claim check](checks.md#the-claim-check) |
| Whether the letter answers the job, and gives a real reason | [What a second reading asks](checks.md#what-a-second-reading-asks) |
| <a id="what-a-program-reads"></a>Whether an employer's program can read the PDF | [What a program reads](checks.md#what-a-program-reads) |

---

[All guides](README.md)
