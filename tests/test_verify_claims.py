"""Tests for verify_claims.py: the claim check on CVs and letters."""

from __future__ import annotations

import html
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import verify_claims

# Every tool the claim check has looked for since before the list was grouped by field: taking one out would
# leave a claim unchecked.
EARLIER_TOOLS = [
    "React",
    "Next.js",
    "TypeScript",
    "JavaScript",
    "Node.js",
    "Vue",
    "Angular",
    "Svelte",
    "SvelteKit",
    "Remix",
    "Gatsby",
    "Astro",
    "Nuxt",
    "Redux",
    "Zustand",
    "MobX",
    "GraphQL",
    "Apollo",
    "tRPC",
    "Prisma",
    "Zod",
    "Tailwind",
    "Sass",
    "Less",
    "CSS Modules",
    "styled-components",
    "Emotion",
    "Storybook",
    "Chromatic",
    "Jest",
    "Vitest",
    "Cypress",
    "Playwright",
    "Testing Library",
    "axe-core",
    "Lighthouse",
    "Biome",
    "ESLint",
    "Prettier",
    "Turborepo",
    "pnpm",
    "Vite",
    "Webpack",
    "Figma",
    "Storyblok",
    "Prismic",
    "DatoCMS",
    "Contentful",
    "Sanity",
    "Strapi",
    "Payload",
    "WordPress",
    "Drupal",
    "Shopify",
    "Kentico",
    "Vercel",
    "Netlify",
    "Cloudflare",
    "AWS",
    "Azure",
    "GCP",
    "Docker",
    "Kubernetes",
    "Terraform",
    "PostgreSQL",
    "Postgres",
    "MySQL",
    "MongoDB",
    "Redis",
    "Supabase",
    "Firebase",
    "SQL",
    "Python",
    "Django",
    "PHP",
    "Laravel",
    "Ruby",
    "Rails",
    "Go",
    "Rust",
    "Java",
    "Kotlin",
    "Swift",
    "React Native",
    "Flutter",
    "Express",
    "Motion",
    "Framer Motion",
    "GSAP",
    "Three.js",
    "WebGL",
    "D3",
    "Amplitude",
    "Optimizely",
    "LaunchDarkly",
    "Segment",
    "Google Analytics",
    "Algolia",
    "Stripe",
    "MCP",
    "Claude Code",
    "OpenAI",
    "LangChain",
    "n8n",
    "Zapier",
    "Sentry",
    "Datadog",
    "GitHub Actions",
    "Jira",
]


class YearsBesideASkill(unittest.TestCase):
    """Years of a career given as years in one tool or skill: a warning, never a failure."""

    def check(self, text: str, evidence: str, name: str = "Sam - Cover letter") -> tuple[int, int]:
        """How many failures and warnings one sentence gives."""
        fails, warns = self.said(text, evidence, name)
        return len(fails), len(warns)

    def said(self, text: str, evidence: str, name: str = "Sam - Cover letter") -> tuple[list[str], list[str]]:
        """The failures and warnings themselves."""
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / f"{name}.html"
            page.write_text(f"<p>{html.escape(text)}</p>", encoding="utf-8")
            return verify_claims.check_file(page, evidence, "", [])

    def test_a_career_total_given_to_a_skill_with_fewer_years_is_a_warning_in_words_or_figures(self) -> None:
        evidence = (
            "- Years of professional experience: 9, all in nursing\n- Critical care: two years\n- Wound care: 18 months\n"
            "- Excel: one year\nUsed Svelte on one site."
        )
        for text in (
            "I have nine years of critical care.",
            "I bring 9 years' experience in critical care.",
            "I've worked in critical care for nine years.",
            "I have nine years of experience in wound care.",
            "I have nine years of using Excel.",
            "I have nine years of working with Excel.",
            "I have nine years in Svelte.",
        ):
            with self.subTest(text):
                self.assertEqual(self.check(text, evidence), (0, 1))
        self.assertEqual(self.check("I have nine years in wound care and critical care.", evidence), (0, 2))
        self.assertEqual(self.check("Nurse with nine years in critical care.", evidence, name="Sam"), (0, 1))
        # Your master CV can repeat the total beside the skill, which settles nothing.
        both = f"{evidence}\nNurse with nine years in critical care."
        self.assertEqual(self.check("I have nine years of critical care.", both), (0, 1))

    def test_true_years_pass_however_the_evidence_gives_them(self) -> None:
        total = "- Years of professional experience: 9, all in teaching"
        for evidence, text in (
            (f"{total}\n- Teaching: four years, at Elm School", "I have nine years' experience in teaching."),
            ("Experience: nine years, all in nursing\n- Nursing: four years in Leeds", "I have nine years in nursing."),
            ("- React: two years, at Acme\n- React: four years, at Brill", "I have six years in React."),
            ("- Accounts: eight years\n- Payroll: two years", "I have eight years in accounts, payroll for two."),
            ("- Accounts: eight years\n- Payroll: two years", "I have eight years in accounts, two with payroll."),
            ("- Accounts: eight years\n- Payroll: two years", "I spent eight years in accounts, payroll since 2024."),
            ("- Welding: 8.5 years", "I have over eight years of welding."),
            ("- Welding: eight and a half years", "I have nearly nine years of welding."),
            ("- Midwifery: 30 months", "I have over two years of midwifery."),
            ("- Midwifery: over a decade", "I have eleven years in midwifery."),
            ("- Python: 2015 to 2019 at Orr, 2021 to now at Pell", "I have nine years of using Python."),
            ("- Excel: a year on a course, then four at work", "I have five years in Excel."),
            ("**Plumbing:** 12 years, with my apprenticeship", "I've been in plumbing for twelve years."),
            ("* Driving: 20+ years", "I have twenty-one years of driving."),
            ("- Photography: weddings, two years; studio, seven years", "I have nine years of photography."),
            ("- Spanish: lived in Spain for six years", "I have six years of Spanish."),
            ("Used Kubernetes at work from 2018 to 2024.", "I have six years of Kubernetes."),
            ("Six years of React, at two agencies.", "I have six years' experience in React."),
            ("- Years of experience: 9, all in React", "I have nine years of React."),
            ("Two jobs at Acme.", "I have six years' experience with Acme."),
            ("- React: two years", "I have nine years of experience, now in React."),
            ("- React: two years", "I have nine years in React coaching."),
            ("- Critical care: two years", "I have three years of critical care."),  # the file may be a year old
        ):
            with self.subTest(text, evidence=evidence):
                self.assertEqual(self.check(text, evidence), (0, 0))

    def test_a_total_given_to_a_tool_is_a_warning_in_a_long_file_that_gives_no_tool_its_years(self) -> None:
        """The numbers and dates of many projects must never add up to years in a tool."""
        here = Path(__file__).parent
        for file, first, second, third, job in (
            ("evidence-without-years.md", "Next.js", "TypeScript", "React", "Frontend engineer"),
            ("evidence-without-years-accounts.md", "Xero", "Excel", "Power BI", "Accountant"),
        ):
            evidence = (here / file).read_text(encoding="utf-8")
            for text, name, warned in (
                (f"I bring six years' commercial experience in {first} and {second}.", "Sam - Cover letter", 2),
                (f"I have 6 years of experience with {third}.", "Sam - Cover letter", 1),
                (f"I have six years of using {first}.", "Sam - Cover letter", 1),
                (f"{job} with six years of commercial experience in {second}, {third} and {first}.", "Sam", 3),
                (f"I have six years of commercial experience, lately in {first}.", "Sam - Cover letter", 0),
                (f"{job} with six years of commercial experience. Works in {first} and {second}.", "Sam", 0),
            ):
                with self.subTest(text, file=file):
                    self.assertEqual(self.check(text, evidence, name), (0, warned))

    def test_a_career_total_that_a_summary_puts_beside_tools_is_not_years_in_them(self) -> None:
        """A draft takes its summary from your master CV's, so the same words there must not vouch for it."""
        web = (
            "- Years of professional experience: 6, in web development\nReact (four years), TypeScript (three years)\n"
            "Frontend engineer with six years' commercial experience in TypeScript and React."
        )
        books = (
            "- Years: 12.5, in finance teams\n- Moved 4 companies to Xero in 2024.\n"
            "I'm an accountant with over 12 years of experience with Xero and Excel."
        )
        for evidence, text, warned in (
            (web, "Frontend engineer with six years' commercial experience in TypeScript and React.", 2),
            (web, "Six years' experience in React.", 1),
            (web, "Six years in React.", 1),
            (books, "Accountant with 12 years of experience with Xero and Excel.", 2),
            (books, "12 years of using Xero.", 1),
        ):
            with self.subTest(text):
                self.assertEqual(self.check(text, evidence, "Sam"), (0, warned))

    def test_a_career_total_is_read_however_the_line_goes_on(self) -> None:
        """The template asks for "[number, and in what]", and people write that in many ways."""
        for total, years in (
            ("- Years of professional experience: 6 (web development)", "six"),
            ("- Years of professional experience: about 6, in web development", "six"),
            ("- Years of professional experience: in web development, 6", "six"),
            ("- Years of professional experience: six and a half (web development)", "six"),
            ("- Years of professional experience: 6 years (2 as a lead)", "six"),
            ("- Years of professional experience: 9 (six years as a lead)", "nine"),
            ("- Years of professional experience: two decades, in web development", "twenty"),
            ("- Experience: 6 (web development)", "six"),
            ("- Experience: about 6, in web development", "six"),
            ("- Experience: 6 years (2 as a lead)", "six"),
            ("- Years of professional experience: 6, in web development", "seven"),  # the total may be a year old
        ):
            summary = f"Frontend engineer with {years} years' commercial experience in React."
            with self.subTest(total, years=years):
                self.assertEqual(self.check(summary, f"{total}\n{summary}", "Sam"), (0, 1))

    def test_a_line_that_is_no_total_leaves_a_true_count_alone(self) -> None:
        """A label such as "Years" can be about one job, so only a count that fits the total is taken for it."""
        for lines, years in (
            ("- Experience: two years in retail", "six"),
            ("## Acme, Developer\n- Years: 3\n## Birch, Developer\n- Years: 3", "six"),
            ("- Experience: one agency and two charities", "two"),
            ("- Years of professional experience: 6, in web development", "five"),
        ):
            summary = f"Frontend engineer with {years} years' commercial experience in React."
            with self.subTest(lines):
                self.assertEqual(self.check(summary, f"{lines}\n{summary}", "Sam"), (0, 0))

    def test_the_warning_says_what_the_evidence_gives_and_what_to_add(self) -> None:
        total = "- Years of professional experience: 6, in web development"
        summary = "Frontend engineer with six years' commercial experience in React."
        _, (only,) = self.said(summary, f"{total}\n{summary}", "Sam")
        self.assertIn("only a summary", only)
        self.assertIn('"React: 6 years" to Evidence.md', only)
        self.assertNotIn("no such count", only)
        self.assertEqual(self.said(summary, f"{total}\n- React: 6 years\n{summary}", "Sam"), ([], []))  # as it says
        for evidence, said in (
            (f"{total}\nReact, CSS.", "gives it no such count"),
            (f"{total}\nEngineer with two years' experience in React.", "gives it no such count"),
            (f"{total}\n- React: four years\n{summary}", "seems to give it 4"),
        ):
            with self.subTest(evidence):
                _, (warning,) = self.said(summary, evidence, "Sam")
                self.assertIn(said, warning)

    def test_true_years_beside_a_career_total_pass(self) -> None:
        """Each line here gives a tool its years, or no line but it gives a total: a true count must stay quiet."""
        total = "- Years of professional experience: 6, in web development"
        summary = "Frontend engineer with six years' commercial experience in React."
        for evidence, text in (
            (f"{total}\n- React: six years\n{summary}", summary),
            (f"{total}\n- Six years' experience in React, at two agencies.", summary),
            (f"{total}\nEngineer with six years of React, at two agencies.", summary),
            (f"{total}\n- React (six years), CSS (one year)\n{summary}", summary),
            (f"{total}\n- React (six years' experience), at two agencies\n{summary}", summary),
            (f"{total}\n- For six years my main tool has been React.\n{summary}", summary),
            (f"{total}\n- Used React daily for the last six years.\n{summary}", summary),
            (f"- Years of professional experience: 6, all in React\n{summary}", summary),
            (f"- Years: 6, in React and CSS\n{summary}", summary),
            (f"{total}\n- Years: 6, in React and CSS\n{summary}", summary),
            (f"- Years: 9 (six years as a lead)\n{summary}", summary),
            (f"- Experience: one agency and two charities\n{summary}", summary),
            (f"- Years in payroll: 6\n- Years of Excel: 6\n{summary}", summary),
            (summary, summary),
            (
                f"{total}\nEngineer with four years' experience in React.",
                "Engineer with four years' experience in React.",
            ),
            (f"{total}\n{summary}", "Frontend engineer with six years' commercial experience, lately in React."),
            (f"{total}\n{summary}", "Six years' commercial experience. Tools: TypeScript, React and CSS."),
            (f"{total}\n{summary}", "Six years' commercial experience (TypeScript, React, CSS)."),
        ):
            with self.subTest(text, evidence=evidence):
                self.assertEqual(self.check(text, f"{evidence}\nTypeScript, CSS.", "Sam"), (0, 0))

    def test_the_length_of_a_job_is_not_years_in_a_tool_used_there(self) -> None:
        evidence = "## Developer, January 2018 to now\n### Shop\n- Built in React."
        self.assertEqual(self.check("I have eight years of React.", evidence), (0, 1))

    def test_years_the_employer_asks_for_are_not_yours(self) -> None:
        for text in (
            "I have two of the five years in critical care you ask for.",
            "You want five years of critical care, and I have two.",
            "Your team has nine years of critical care behind it.",
        ):
            with self.subTest(text):
                self.assertEqual(self.check(text, "- Critical care: two years"), (0, 0))


class Claims(unittest.TestCase):
    def check(self, html: str, evidence: str, advert: str = "") -> tuple[list[str], list[str]]:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text(html, encoding="utf-8")
            return verify_claims.check_file(cv, evidence, advert, [])

    def letter(
        self, text: str, evidence: str = "", advert: str = "", employer: str = ""
    ) -> tuple[list[str], list[str]]:
        """The same check on a cover letter of this one paragraph."""
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "Sam Lee - Cover letter.html"
            page.write_text(f"<p>{html.escape(text)}</p>", encoding="utf-8")
            return verify_claims.check_file(page, evidence, advert, [], employer)

    def test_a_number_the_evidence_does_not_hold_fails_and_one_it_holds_passes(self) -> None:
        letter = "<p>I moved 1,200 product pages to the new templates.</p>"
        fails, _ = self.check(letter, "Moved 900 product pages to the new templates.")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("number 1200", fails[0])
        self.assertEqual(self.check(letter, "Moved 1,200 product pages to the new templates.")[0], [])

    def test_a_number_in_billions_is_not_backed_by_the_same_number_in_millions(self) -> None:
        page = "<p>I built the site for a company that turns over £2bn.</p>"
        self.assertEqual(len(self.check(page, "Built the site for a company that turns over £2m.")[0]), 1)
        self.assertEqual(self.check(page, "Built the site for a company that turns over £2bn.")[0], [])

    def ruled(self, text: str, **rule: Any) -> tuple[list[str], list[str]]:
        """What one claim rule about Zebra makes of a letter's sentence."""
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "Sam Lee - Cover letter.html"
            page.write_text(f"<p>{text}</p>", encoding="utf-8")
            rules = [{"pattern": "Zebra", "message": "claims Zebra"} | rule]
            return verify_claims.check_file(page, "", "", rules)

    def test_a_rule_that_skips_gaps_fails_a_claim_and_passes_a_sentence_that_admits_the_gap(self) -> None:
        self.assertEqual(len(self.ruled("I used Zebra daily.", skip_if_gap=True)[0]), 1)
        self.assertEqual(self.ruled("I have not used Zebra yet.", skip_if_gap=True)[0], [])
        self.assertEqual(len(self.ruled("I have not used Zebra yet.")[0]), 1)  # a rule that does not skip them

    def test_a_rule_with_no_level_is_a_failure_and_one_set_to_warn_is_a_warning(self) -> None:
        fails, warns = self.ruled("I used Zebra daily.")
        self.assertEqual((len(fails), warns), (1, []))
        fails, warns = self.ruled("I used Zebra daily.", level="warn")
        self.assertEqual((fails, len(warns)), ([], 1))

    def test_a_tool_the_evidence_does_not_hold_fails_even_when_the_advert_names_it(self) -> None:
        letter = "<p>I built the design system in Svelte.</p>"
        fails, _ = self.check(letter, "Built the design system in React.", advert="We use Svelte.")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("names Svelte", fails[0])
        self.assertIn("(it is in the advert)", fails[0])
        self.assertEqual(self.check(letter, "Built the design system in Svelte.")[0], [])

    def test_a_tool_of_every_field_is_looked_for(self) -> None:
        for tool in (
            "NestJS", "Spring Boot", "C#", "C++", "DynamoDB", "PySpark", "MATLAB", "Assembly", "Power BI", "Xcode", "Unreal Engine",
            "Ansible", "Selenium", "Burp Suite", "MITRE ATT&CK",
        ):  # fmt: skip
            with self.subTest(tool):
                line = f"<li>Led the work in {html.escape(tool)}, with tests.</li>"
                self.assertIn(f"names {tool}, which", self.check(line, "Led the work.")[0][0])
                self.assertEqual(self.check(line, f"Led the work in {tool}.")[0], [])

    ORDINARY = (
        "Swift replies matter to a support team.",
        "Express doubts early, and write them down.",
        "Go further than the brief asks.",
        "Less code meant fewer bugs.",
        "Swift and clear replies matter.",
        "Sanity tests ran each night.",
    )

    def test_an_ordinary_word_that_opens_a_letters_sentence_is_a_reread(self) -> None:
        for sentence in self.ORDINARY:
            with self.subTest(sentence):
                fails, warns = self.letter(sentence)
                self.assertEqual(fails, [])
                self.assertIn("or an ordinary word here", warns[0])
        for sentence in ("They chose to go on, swift to express doubts.", "In Spring 2026 the relaunch began."):
            with self.subTest(sentence):
                self.assertEqual(self.letter(sentence), ([], []))

    def test_the_same_words_on_a_cv_always_fail(self) -> None:
        for sentence in (*self.ORDINARY, "Rust rewrite of the billing engine.", "Go back-end for payments."):
            with self.subTest(sentence):
                self.assertTrue(self.check(f"<li>{sentence}</li>", "Led the work.")[0])

    def test_a_letters_sentence_about_the_writer_fails(self) -> None:
        for sentence in (
            "Go has been my main language for five years.",
            "Swift client for iOS, which I wrote.",
            "Rust services we ran in production.",
            "Express for our public API.",
            "Go was what they gave us.",
        ):
            with self.subTest(sentence):
                self.assertTrue(self.letter(sentence)[0])

    def test_only_the_word_that_opens_the_sentence_can_be_an_ordinary_one(self) -> None:
        self.assertIn("names Go,", "".join(self.letter("Go to market was rebuilt in Go.")[0]))

    def test_a_name_with_a_version_is_never_an_ordinary_word(self) -> None:
        self.assertIn("names Swift,", "".join(self.letter("Swift5 client for iOS.")[0]))

    def test_a_letters_sentence_fails_when_the_advert_names_the_tool(self) -> None:
        for sentence in ("Go and gRPC services.", "Swift client for iOS.", "Express for the public API."):
            with self.subTest(sentence):
                fails, _ = self.letter(sentence, advert="We use Go, Swift and Express.")
                self.assertIn("(it is in the advert)", fails[0])

    def test_a_name_that_can_only_be_the_tool_fails_in_any_letter(self) -> None:
        for sentence in ("Swift, Kotlin and more.", "The apps are in Swift.", "Rust"):
            with self.subTest(sentence):
                self.assertTrue(self.letter(sentence)[0])

    def test_a_surname_in_the_greeting_is_no_tool(self) -> None:
        for greeting in (
            "Dear Ms Jenkins,",
            "Dear Ms. Jenkins,",
            "Dear Dr. Jenkins:",
            "Hello Jenkins",
            "Dear Jenkins team,",
        ):
            with self.subTest(greeting):
                self.assertEqual(self.letter(greeting), ([], []))
        for sentence in (
            "Hi, I ran Jenkins for years,",
            "Dear Ms Jenkins, I ran Jenkins for years.",
            "Dear team I ran the builds in Jenkins",
            "Hello I use Jenkins",
        ):
            with self.subTest(sentence):
                self.assertTrue(self.letter(sentence)[0])

    def test_the_employers_name_is_no_tool_where_the_sentence_uses_it(self) -> None:
        for company in ("Grafana Labs", "Unity Technologies", "SAS Institute", "Acme SAS"):
            with self.subTest(company):
                self.assertEqual(self.letter(f"What draws me to {company} is its work.", employer=company), ([], []))
                self.assertEqual(self.letter(f"{company}'s work is why I write.", employer=company), ([], []))
        for sentence in (
            "I ran Grafana for five years.",
            "Joining Grafana Labs suits me, as I ran Grafana for five years.",
        ):
            with self.subTest(sentence):
                self.assertIn("names Grafana", self.letter(sentence, employer="Grafana Labs")[0][0])

    def test_an_employers_name_inside_a_tools_name_excuses_nothing(self) -> None:
        for company, tool in (
            ("Google", "Google Analytics"),
            ("GitHub", "GitHub Actions"),
            ("Oracle", "Oracle Database"),
        ):
            with self.subTest(company):
                self.assertIn(f"names {tool}", self.letter(f"I set up {tool} for 40 sites.", employer=company)[0][0])

    def test_a_tool_is_the_same_whatever_its_first_letter_or_version(self) -> None:
        for said, evidence in (
            ("Pandas and tests.", "Cleaned data in pandas."),
            ("Cleaned data in pandas.", "Pandas"),
            ("Scikit-learn models.", "Models in scikit-learn."),
            ("Services in C++17.", "C++ services."),
            ("Services in C++.", "Services in C++17."),
            ("Scripts in Python3.", "Python scripts."),
        ):
            with self.subTest(said):
                self.assertEqual(self.check(f"<li>{said}</li>", evidence)[0], [])
                self.assertTrue(self.check(f"<li>{said}</li>", "Led the work.")[0])

    def test_a_name_that_ends_in_a_digit_takes_no_version(self) -> None:
        self.assertEqual(self.check("<li>Reports in D365.</li>", "Led the work.")[0], [])

    def test_your_own_list_with_no_ordinary_words_named_still_works(self) -> None:
        with mock.patch.object(verify_claims, "ALSO_WORDS", frozenset()):
            self.assertTrue(self.letter("Swift replies matter.")[0])

    def test_every_ordinary_word_is_a_tool_on_the_list_and_none_is_listed_twice(self) -> None:
        self.assertLessEqual(verify_claims.ALSO_WORDS, set(verify_claims.TOOLS))
        self.assertEqual(len(verify_claims.TOOLS), len(set(verify_claims.TOOLS)))

    def test_no_tool_has_left_the_list(self) -> None:
        self.assertLessEqual(set(EARLIER_TOOLS), set(verify_claims.TOOLS))

    def test_a_tool_named_as_a_gap_you_are_closing_is_not_a_claim(self) -> None:
        fails, _ = self.check("<p>Svelte would be new to me, and I am learning it now.</p>", "React.")
        self.assertEqual(fails, [])

    def test_a_figure_with_a_plus_sign_is_still_checked(self) -> None:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text(
                "<p>+44 7700 900123</p><p>Raised conversion +350% with a GraphQL rewrite.</p>", encoding="utf-8"
            )
            fails, _ = verify_claims.check_file(cv, "Built React sites.", "", [])
        self.assertTrue(any("number 350" in f for f in fails), fails)
        self.assertTrue(any("GraphQL" in f for f in fails), fails)
        self.assertFalse(any("7700" in f or "900123" in f for f in fails), fails)  # a phone line is skipped

    def test_a_small_number_that_makes_a_claim_is_checked(self) -> None:
        evidence = "Rebuilt the product pages in React."
        for claim, number in [
            ("I cut load times by 42% on the product pages.", "42"),
            ("I cut load times by 42 per cent on the product pages.", "42"),
            ("The rebuild made the pages 3x faster.", "3"),
            ("The rebuild made the pages 2.5× faster.", "2.5"),
            ("I saved the team £40k a year in licences.", "40k"),
            ("The platform served 2m users a month.", "2m"),
            ("The API handled 1bn requests a year.", "1bn"),
            ("I won a $2m contract for the agency.", "2m"),
            ("I saved the team $50 a month in hosting.", "50"),
            ("I saved the team £2000 a year in hosting.", "2000"),
            ("I cut the build time by 12 minutes.", "12"),
            ("I grew sign-ups to 500k a month.", "500k"),
            ("I cut the backlog by 12 decisions a week.", "12"),
            ("I sped up the build by 5 junior developers' estimates.", "5"),
        ]:
            with self.subTest(claim):
                fails, _ = self.check(f"<p>{claim}</p>", evidence)
                self.assertEqual(len(fails), 1, fails)
                self.assertIn(f"number {number} ", fails[0])

    def test_a_small_claim_the_evidence_holds_passes(self) -> None:
        letter = "<p>I cut load times by 42% and made the pages 3x faster.</p>"
        self.assertEqual(self.check(letter, "Cut load times by 42 per cent, 3x faster.")[0], [])

    def test_a_size_matches_the_same_number_written_out_in_full(self) -> None:
        self.assertEqual(
            self.check("<p>I saved £40k and served 2.5m users.</p>", "Saved £40,000; 2,500,000 users.")[0], []
        )
        self.assertEqual(self.check("<p>I saved £40,000 a year.</p>", "Saved £40k a year.")[0], [])

    def test_a_decimal_or_a_version_number_needs_evidence_like_any_other_number(self) -> None:
        for claim, number in [
            ("I trained the site team on version 4.1 of the code.", "4.1"),
            ("I moved the clinic's records to version 2.1 of the coding standard.", "2.1"),
            ("I wrote the lesson plans for syllabus 2.0.", "2.0"),
            ("I kept the kiln within 2.2 degrees of its target.", "2.2"),
            ("I drove 2.5 miles between the two depots.", "2.5"),
        ]:
            with self.subTest(claim):
                fails, _ = self.check(f"<p>{claim}</p>", "Trained the team, and kept the records.")
                self.assertEqual(len(fails), 1, fails)
                self.assertIn(f"number {number} ", fails[0])
                self.assertEqual(self.check(f"<p>{claim}</p>", claim), ([], []))

    def test_small_counts_years_and_dates_stay_allowed(self) -> None:
        letter = "<p>I have 3 years of React and led 2 teams.</p><p>I shipped it by 2024 and finished by 12 May and by 3 September.</p>"
        self.assertEqual(self.check(letter, "Built React sites.")[0], [])

    def test_a_number_the_advert_and_the_evidence_both_hold_passes(self) -> None:
        advert = "Our best hires have cut page load times by 47%."
        letter = "<p>I cut page load times by 47% at Northwind.</p>"
        self.assertEqual(self.check(letter, "Cut page load times by 47 per cent.", advert), ([], []))

    def test_a_missing_evidence_file_stops_with_how_to_make_one(self) -> None:
        from unittest import mock

        from rolecrawl import verify_claims

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"),
            self.assertRaises(SystemExit) as stop,
        ):
            verify_claims.sources(Path(tmp))
        self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
        self.assertIn("evidence_file", str(stop.exception.code))

    def test_the_advert_s_text_has_the_company_and_title_from_the_index(self) -> None:
        from unittest import mock

        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            role = Path(tmp) / "Roles" / "Acme, Engineer"
            role.mkdir(parents=True)
            (role / "Ad.md").write_text("---\nsource: x\n---\n\nWe build widgets.\n", encoding="utf-8")
            (role / "Index.md").write_text('---\ncompany: "Acme"\nrole: "Svelte Engineer"\n---\n', encoding="utf-8")
            (Path(tmp) / "Evidence.md").write_text("React.", encoding="utf-8")
            verify_claims._load()
            with (
                mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"),
                mock.patch.object(verify_claims, "_cfg", verify_claims._cfg | {"roles_dir": Path(tmp) / "Roles"}),
            ):
                supported, advert = verify_claims.sources(Path(tmp) / role.name)
        self.assertIn("Acme: Svelte Engineer", advert)
        self.assertNotIn("Svelte", supported)


class NumbersInOtherLanguages(unittest.TestCase):
    """A number is read as the document's language writes it: "1.000" is a thousand in German, and a decimal in English."""

    def check(self, text: str, evidence: str, lang: str = "de", advert: str = "", **letter: str) -> list[str]:
        """The failures of one sentence on a CV in `lang`, or in a letter when a `locale` is given."""
        return self.both(text, evidence, lang, advert, **letter)[0]

    def both(
        self, text: str, evidence: str, lang: str = "de", advert: str = "", **letter: str
    ) -> tuple[list[str], list[str]]:
        """The failures and the warnings of the same."""
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / ("Sam Lee - Cover letter.html" if letter else "Sam Lee - Acme.html")
            tag = f'<html lang="{lang}">' if lang else "<html>"
            page.write_text(f"<!doctype html>\n{tag}\n<body><p>{html.escape(text)}</p></body>", encoding="utf-8")
            return verify_claims.check_file(page, evidence, advert, [], **letter)

    def test_a_true_number_passes_in_german_whichever_way_the_evidence_writes_it(self) -> None:
        for text, *written in (
            ("Fehler sanken von 9 auf 5 je 1.000 Positionen.", "5 per 1,000 lines", "5 per 1000 lines", "5 je 1.000"),
            ("Shop mit 1.234.567 Artikeln.", "1,234,567 items", "1234567 items", "1.234.567 Artikel"),
            ("Kosten um 1.200,50 € gesenkt.", "saved €1,200.50", "saved €1200.50", "1.200,50 € gespart"),
            ("Ausfälle um 1,5 % gesenkt.", "cut faults by 1.5%", "Ausfälle um 1,5 % gesenkt"),
            ("Ausschuss auf 3,5, dann auf 2,5 Teile gesenkt.", "scrap down to 3.5, then 2.5 parts"),
            ("Strecke von 3,125 km vermessen.", "surveyed 3.125 km", "3,125 km vermessen"),
            ("Budget von €1,5m geführt.", "ran a budget of €1,500,000", "ran a budget of €1.5m"),
            ("Umstieg auf Version 4.1 und 0.125 Sekunden Ladezeit.", "version 4.1, 0.125 seconds"),
            ("Lager mit 1,200 Plätzen, seit 2019 in 3 Schichten.", "1200 bays"),  # as English writes it
        ):
            for evidence in written:
                with self.subTest(text, evidence=evidence):
                    self.assertEqual(self.check(text, evidence), [])

    def test_a_number_with_a_word_for_its_size_matches_the_same_number_written_out(self) -> None:
        for lang, text, *written in (
            ("de", "Budget von 1,5 Mio. € geführt.", "€1.5m", "1,500,000", "1.500.000 €", "1,5 Mio. €", "1.5 million"),
            ("de", "Umsatz von 12,5 Mrd. €, 150 Tausend Kunden.", "€12.5bn, 150k customers", "12.5 billion, 150,000"),
            ("de-CH", "Budget von 1.5 Mio. CHF geführt.", "CHF 1.5m", "1.5 million"),
            ("es", "Más de 2,5 millones de visitas y 5 mil clientes.", "2.5m visits, 5,000 clients"),
            ("es", "Ventas de 3,5 mil millones.", "sales of €3.5bn"),
            ("fr", "Budget de 1,5 M€ et de 2,5M€.", "€1.5m and €2.5m", "1,500,000 and 2,500,000"),
            ("cs", "Rozpočet 1,5 mil. Kč.", "1.5m CZK"),
        ):
            for evidence in written:
                with self.subTest(text, evidence=evidence):
                    self.assertEqual(self.both(text, evidence, lang), ([], []))

    def test_the_words_for_a_size_are_known_in_each_language(self) -> None:
        """One word for a thousand, a million and a thousand million each, as Unicode's CLDR gives them."""
        for langs, thousand, million, milliard in (
            ("de lb", "Tausend", "Millionen", "Mrd."),
            ("nl", "duizend", "miljoen", "mld."),
            ("fr", "mille", "millions", "milliards"),
            ("es", "mil", "millones", "mil millones"),
            ("pt", "mil", "milhões", "bilhões"),
            ("pt-PT", "mil", "milhões", "mil milhões"),
            ("it", "mila", "milioni", "Mld"),
            ("ca", "milers", "milions", "milers de milions"),
            ("ro", "de mii", "de milioane", "de miliarde"),
            ("pl", "tysięcy", "milionów", "miliardów"),
            ("cs sk", "tisíc", "mil.", "miliardy"),
            ("sl", "tisoč", "milijonov", "milijard"),
            ("hr bs", "tisuća", "milijuna", "milijardi"),
            ("sr", "хиљада", "милиона", "милијарди"),
            ("mk bg", "илјади", "милиони", "милијарди"),
            ("ru", "тысяч", "миллионов", "млрд"),
            ("uk be", "тисяч", "мільйонів", "мільярдів"),
            ("da", "tusind", "mio.", "mia."),
            ("nb nn no", "tusen", "mill.", "mrd."),
            ("sv", "tusen", "mn", "md"),
            ("is", "þúsund", "milljónir", "milljarðar"),
            ("fi et", "tuhatta", "miljoonaa", "miljardia"),
            ("lv", "tūkstošu", "miljoni", "mljrd."),
            ("lt", "tūkstančių", "milijonų", "mlrd."),
            ("hu", "ezer", "millió", "milliárd"),
            ("el", "χιλιάδες", "εκατομμύρια", "δισ."),
            ("tr", "bin", "milyon", "milyar"),
            ("sq", "mijë", "milion", "miliard"),
            ("id", "ribu", "juta", "miliar"),
            ("vi", "nghìn", "triệu", "tỷ"),
        ):
            for lang in langs.split():
                for word, evidence in ((thousand, "2,500"), (million, "2,500,000"), (milliard, "2,500,000,000")):
                    with self.subTest(lang, word=word):
                        self.assertEqual(self.both(f"X: 2,5 {word} x", evidence, lang), ([], []))
                        self.assertNotEqual(self.both(f"X: 2,5 {word} x", "2,600", lang), ([], []))

    def test_a_true_number_that_still_fails_passes_once_the_evidence_writes_it_as_the_draft_does(self) -> None:
        """The two that docs/application-rules.md names, with what it says to do."""
        for text, evidence, lang in (
            ("I sorted 1,000 parts a day.", "1.000 Teile am Tag sortiert.", "en"),
            ("J'ai trié 1 000 pièces par jour.", "sorted 1,000 parts a day", "fr"),
            ("Ich habe 1'000 Teile am Tag sortiert.", "sorted 1,000 parts a day", "de-CH"),
        ):
            with self.subTest(text):
                self.assertNotEqual(self.check(text, evidence, lang), [])
                self.assertEqual(self.check(text, f"{evidence}\n{text}", lang), [])

    def test_a_short_decimal_the_evidence_does_not_hold_only_warns(self) -> None:
        """A word after it can be a size the check has never heard of, so a true number could be the one that fails."""
        for text in ("Shop mit 1,5 Tsd. Artikeln.", "Mit 3,5 Jahren im Lager.", "Shop mit 1,5 Mio. Artikeln."):
            with self.subTest(text):
                fails, warns = self.both(text, "1,600 items")
                self.assertEqual((fails, len(warns)), ([], 1))
                self.assertIn("is in none of", warns[0])
        fails, warns = self.both("Ich kenne 1,5 Tsd. Artikel.", "React.", advert="Our shop has 1.5 rooms.")
        self.assertEqual((fails, len(warns)), ([], 1))
        for text in ("Rund 12,5 Stunden gespart.", "Kosten um 3,5 % gesenkt.", "Von €3,5 auf 3,5 je Teil."):
            with self.subTest(text):
                self.assertEqual(len(self.check(text, "none")), 1)

    def test_a_number_the_evidence_does_not_hold_still_fails_in_german(self) -> None:
        for text, evidence, number in (
            ("Shop mit 1.000 Artikeln.", "900 items, 1 shop, 100 orders", "1.000"),
            ("Shop mit 2.000 Artikeln.", "React.", "2.000"),  # no year, though 2000 can be one
            ("Shop mit 1.234.567 Artikeln.", "1,234 items", "1.234.567"),
            ("Ausfälle um 3,5 % gesenkt.", "cut faults by 35%", "3,5"),
            ("Ausfälle um 35 % gesenkt.", "Ausfälle um 3,5 % gesenkt", "35"),
            ("Strecke von 0.125 km vermessen.", "surveyed 125 km", "0.125"),
        ):
            with self.subTest(text):
                fails = self.check(text, evidence)
                self.assertEqual(len(fails), 1, fails)
                self.assertIn(f"number {number} is in none", fails[0])
        only_theirs = self.check("Shop mit 1.000 Artikeln.", "React.", advert="Our shop has 1,000 items.")
        self.assertIn("number 1.000 comes only from the advert", " ".join(only_theirs))

    def test_a_full_stop_is_a_decimal_sign_in_english(self) -> None:
        for lang in ("en", "en-GB", "en-DE", "EN_us"):
            for text, evidence in (
                ("Cut the wait to 3.125 seconds.", "3,125 seconds"),
                ("Cut the wait to 1.5 seconds.", "15 seconds"),
                ("Kept 1.000 of the gauge.", "1,000 gauges"),
                ("Moved 3,125 pages.", "3.125 pages"),
            ):
                with self.subTest(text, lang=lang):
                    self.assertEqual(len(self.check(text, evidence, lang)), 1)
                    self.assertEqual(self.check(text, text, lang), [])

    def test_each_language_writes_a_thousand_and_a_decimal_its_own_way(self) -> None:
        for lang, thousand, decimal in (
            *(
                (lang, True, True)
                for lang in ("de-DE", "de_AT", "nl", "es", "es-AR", "it-IT", "pt-BR", "da", "sr-Latn-RS")
            ),
            *((lang, False, True) for lang in ("fr", "fr-CH", "pl-PL", "sv")),
            *((lang, False, False) for lang in ("de-CH", "it-CH", "es-MX", "es-419", "ja", "")),
        ):
            with self.subTest(lang):
                self.assertEqual(self.check("Shop: 1.000", "1000 items", lang) == [], thousand)
                self.assertEqual(self.check("Shop: 3,5 %", "3.5%", lang) == [], decimal)

    def test_a_letter_is_read_in_the_language_of_locale_and_a_cv_in_that_of_its_page(self) -> None:
        """A letter borrows the head of your master CV, whose language can be another one."""
        text, evidence = "Shop mit 1.000 Artikeln.", "1,000 items"
        self.assertEqual(self.check(text, evidence, "en", locale="de-DE"), [])
        self.assertEqual(len(self.check(text, evidence, "de", locale="en-GB")), 1)

    def test_the_locale_setting_reaches_the_check_and_stands_in_for_a_cv_with_no_language(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            verify_claims._load()
            folder = Path(tmp) / "Acme"
            folder.mkdir()
            for kind in ("Cover letter (Acme)", "Acme"):
                page = folder / f"{verify_claims.NAME} - {kind}.html"
                page.write_text("<html><p>Shop mit 1.000 Artikeln.</p></html>", encoding="utf-8")
            (Path(tmp) / "Evidence.md").write_text("1,000 items", encoding="utf-8")
            for locale, failed in (("de-DE", 0), ("en-GB", 1)):
                cfg = verify_claims._cfg | {"roles_dir": Path(tmp), "locale": locale, "claim_rules": []}
                with (
                    self.subTest(locale),
                    mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"),
                    mock.patch.object(verify_claims, "MASTER", None),
                    mock.patch.object(verify_claims, "_cfg", cfg),
                ):
                    checked = verify_claims.check_folder(folder)
                    self.assertEqual([len(fails) for fails, _ in checked.values()], [failed, failed])


class ContactLines(unittest.TestCase):
    """An address or a phone number is no claim, and never excuses the claim beside it."""

    def problems(self, line: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text(f"<p>{html.escape(line)}</p>", encoding="utf-8")
            return verify_claims.check_file(cv, "Built sites in React.", "", [])[0]

    def test_a_claim_that_holds_an_address_is_checked(self) -> None:
        for line, found in (
            ("Moved 5,475 redirects: https://example.com/moves", "number 5475"),
            ("Rebuilt example.com in Svelte.", "names Svelte"),
            ("Cut load times by 42% for www.example.org.", "number 42"),
            ("I wrote to sam@example.com about 1,200 pages.", "number 1200"),
            ("Raised sign-ups +350% on example.com.", "number 350"),
            ("Call +44 7700 900123 to hear how I led 450 people.", "number 450"),
            ("Wrote the @angular/core docs in Svelte.", "names Svelte"),
            ("Node.js/Svelte services: https://example.com", "names Svelte"),
            ("+1 555 010 0199 (450 talks given)", "number 450"),
            ("+34 600 123 456 - 450 projects", "number 450"),
            ("Upgraded svelte@3.59.2 to svelte@4.2.1", "number 3.59"),
            ("React, Svelte, Socket.io, Kubernetes", "names Svelte"),
            ("Built with socket.io/Svelte", "names Svelte"),
            ("Built with asp.net/Svelte", "names Svelte"),
            ("React, Svelte, Socket.io, Kubernetes", "names Kubernetes"),
            ("Lead Engineer, Svelte and Kubernetes · acme.io · 450 Sites", "names Svelte"),
            ("Lead Engineer, Svelte and Kubernetes · acme.io · 450 Sites", "number 450"),
            ("React · Svelte · " + "TypeScript · " * 12 + "github.com/x", "names Svelte"),
            ("Svelte · sam@example.com", "names Svelte"),  # tools are read on a contact line too
            ("SITES " * 20 + "450 · sam@example.com", "number 450"),  # too long for a contact line
        ):
            with self.subTest(line):
                self.assertIn(found, " ".join(self.problems(line)))

    def test_a_contact_line_passes(self) -> None:
        for line in (
            "sam@example.com | +44 7700 900123 | Leeds, UK | https://example.com/work/2048",
            "Leeds, UK · 07700 900123 · sam.lee99@example.com · github.com/samlee1234",
            "+44 (0)7700 900123",
            "Email: sam@example.com, phone: (555) 010-0199",
            "1205 Main Street, Austin, TX 78701 | sam@example.com",
            "Madrid · +34 600 123 456 · sam@example.com",
            "Madrid · 600 123 456 · sam@example.com",
            "Portfolio: https://example.com/case-study-1200 (password: open)",
            "My work is at https://example.com/svelte/2048, and I can start in May.",
            "linkedin.com/in/sam-lee-123456",
            "Calle Mayor 5, 28013 Madrid · www.example.com",
            "28013 Madrid · sam@example.com · samlee.io",
            "sam@example.com | samlee.io/work/2048",
            "+1 (555) 010-0199 | samlee.github.io",
        ):
            with self.subTest(line):
                self.assertEqual(self.problems(line), [])


class KnownGaps(unittest.TestCase):
    """Only the Known gaps section of Evidence.md is gaps: what stands before and after it is evidence."""

    def supported(self, evidence: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Evidence.md").write_text(evidence, encoding="utf-8")
            with mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"):
                return verify_claims.sources(Path(tmp))[0]

    def test_a_section_after_the_gaps_is_evidence(self) -> None:
        for after in ("## Certifications", "# Certifications"):
            with self.subTest(after):
                found = self.supported(f"React.\n\n## Known gaps\n\n- Svelte.\n\n{after}\n\nTerraform.\n")
                self.assertIn("React", found)
                self.assertIn("Terraform", found)
                self.assertNotIn("Svelte", found)

    def test_a_deeper_heading_or_a_comment_in_code_stays_in_the_gaps(self) -> None:
        for inside in (
            "### Tools",
            "###### Tools",
            "```sh\n# install\n```",
            "~~~\n## Tools\n```\n## More\n~~~",
            "#tools",
        ):
            with self.subTest(inside):
                found = self.supported(f"React.\n## Known gaps\n{inside}\n- Svelte.\n## Work\nTerraform.\n")
                self.assertNotIn("Svelte", found)
                self.assertIn("Terraform", found)

    def test_a_code_block_left_open_above_the_gaps_hides_none_of_them(self) -> None:
        self.assertNotIn("Svelte", self.supported("```\nReact.\n## Known gaps\n- Svelte.\n"))

    def test_a_quoted_heading_starts_the_gaps_and_ends_only_quoted_ones(self) -> None:
        for gaps in ("> ## Known gaps\n> - Svelte.\n> ## Work\n", "## Known gaps\n> ## Note\n- Svelte.\n## Work\n"):
            with self.subTest(gaps):
                found = self.supported(f"React.\n{gaps}Terraform.\n")
                self.assertNotIn("Svelte", found)
                self.assertIn("Terraform", found)

    def test_every_gaps_section_is_left_out_at_any_level(self) -> None:
        found = self.supported(
            "## Work\n### Known gaps\n- Svelte.\n### Site\nReact.\n## Known Gaps (tools)\n- Kotlin.\n"
        )
        self.assertIn("React", found)
        self.assertNotIn("Svelte", found)
        self.assertNotIn("Kotlin", found)


class AdvertNumbers(unittest.TestCase):
    """A number only the advert holds is the employer's: it fails when claimed as yours, and is a warning otherwise."""

    EVIDENCE = "Rebuilt the product pages in React at Northwind. Saved £40,000 a year in licences."
    ADVERT = (
        "Our best hires have cut page load times by 47%. Join a team of 300 engineers on our £2m platform. "
        "The role pays £40k."
    )

    def check(self, html: str, name: str = "Ada Lovelace - Cover letter (Acme).html") -> tuple[list[str], list[str]]:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / name
            page.write_text(html, encoding="utf-8")
            return verify_claims.check_file(page, self.EVIDENCE, self.ADVERT, [])

    def assert_fails_as_the_adverts(self, sentence: str, number: str) -> None:
        fails, warns = self.check(f"<p>{sentence}</p>")
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith(f"number {number} comes only from the advert"), fails)
        self.assertIn("remove it or use a figure from your evidence", fails[0])
        self.assertEqual([w for w in warns if "number" in w], [])

    def assert_warns(self, sentence: str, number: str) -> None:
        fails, warns = self.check(f"<p>{sentence}</p>")
        self.assertEqual(fails, [])
        self.assertEqual(len(warns), 1, warns)
        self.assertTrue(warns[0].startswith(f"number {number} comes only from the advert"), warns)

    def test_a_letter_claiming_the_adverts_number_in_the_first_person_fails(self) -> None:
        for sentence in [
            "I cut load times by 47% on the product pages.",
            "My rebuild cut load times by 47%.",
            "The rebuild gave me a 47% drop in load times.",
            "I've cut load times by 47% before.",
            "You mention a 47% drop, and I have done the same.",
            "I would help your 300 staff.",
            "I have not yet led a team of 300 engineers.",
        ]:
            with self.subTest(sentence):
                self.assert_fails_as_the_adverts(sentence, "47" if "47" in sentence else "300")

    def test_a_letter_quoting_the_employers_own_figure_only_warns(self) -> None:
        for sentence, number in [
            ("Your team of 300 engineers is growing fast.", "300"),
            ("The £2m platform you are building is the reason for this letter.", "2m"),
            ("Your 300 engineers, i.e. the whole team, ship every week.", "300"),
        ]:
            with self.subTest(sentence):
                self.assert_warns(sentence, number)

    def test_a_letter_claim_made_with_we_is_a_warning_not_a_failure(self) -> None:
        # Decision 0010 names "I", "my" and "me" only: "we" can be the employer and you together.
        self.assert_warns("We reduced load times by 47% at Northwind.", "47")

    def test_the_warning_quotes_only_the_number_and_the_drafts_own_sentence(self) -> None:
        _, warns = self.check("<p>Your team of 300 engineers is growing fast.</p>")
        expected = (
            "number 300 comes only from the advert: reread that this sentence quotes the employer "
            'and claims nothing for you: "Your team of 300 engineers is growing fast."'
        )
        self.assertEqual(warns, [expected])
        self.assertNotIn("best hires", warns[0])

    def test_a_cv_line_with_a_number_only_the_advert_holds_fails(self) -> None:
        for bullet, number in [
            ("Cut page load times by 47% across the product pages.", "47"),
            ("Led a team of 300 engineers.", "300"),
        ]:
            with self.subTest(bullet):
                fails, warns = self.check(f"<ul><li>{bullet}</li></ul>", name="Ada Lovelace - Acme.html")
                self.assertEqual(len(fails), 1, fails)
                self.assertTrue(fails[0].startswith(f"number {number} comes only from the advert"), fails)
                self.assertEqual(warns, [])

    def test_a_number_the_evidence_writes_another_way_still_passes(self) -> None:
        self.assertEqual(self.check("<p>I saved £40k a year in licences.</p>"), ([], []))
        self.assertEqual(
            self.check("<ul><li>Saved £40k a year in licences.</li></ul>", name="Ada Lovelace - Acme.html"), ([], [])
        )

    def test_a_number_in_neither_the_evidence_nor_the_advert_fails_as_before(self) -> None:
        fails, warns = self.check("<p>Your team of 450 engineers is growing fast.</p>")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("number 450 is in none of Evidence.md, the master CV or the advert", fails[0])
        self.assertEqual(warns, [])


class LengthOfOneJob(unittest.TestCase):
    """A letter that opens with how long one job lasted fails, unless it gives a longer count of years too."""

    def fails(
        self, *paragraphs: str, name: str = "Sam Lee - Cover letter (Northwind).html", evidence: str = ""
    ) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / name
            body = "".join(f"<p>{html.escape(p)}</p>" for p in ("Dear team,", *paragraphs))
            page.write_text(
                f'<p>Sam Lee, 1 High Street, Leeds, UK, for hire</p><div class="letter">{body}</div>', encoding="utf-8"
            )
            return verify_claims.check_file(page, evidence, "", [], "Northwind")[0]

    OPENING = "For the last two years I've built client sites at Acme."

    def test_an_opening_that_gives_only_the_length_of_one_job_fails(self) -> None:
        for text in (
            self.OPENING,
            "For two years I have built client sites.",
            "Over the past 2 years, I\u2019ve built client sites, and your editor is close to that work.",
            "I've built and run client sites in the last two years.",
            "I've just finished two years building client sites for charities.",
            "I'm a developer who has spent the last two years at Acme.",
            "I've spent over two years building client sites that charities use.",
            "I've spent the last two years building tools used by clinics, and your editor is close to that.",
            "I'm applying for your platform role after two years at Acme.",
            "I'd like to bring what I know to the platform role after two years at Acme.",
            "My two years with Acme taught me to write things down.",
            "I'm a web developer applying for the platform role. In the last two years I rebuilt the booking pages.",
        ):
            with self.subTest(text):
                found = self.fails(text)
                self.assertEqual(len(found), 1, found)
                self.assertIn("the opening says how long one job lasted", found[0])
                self.assertIn("give your total experience if your evidence states it", found[0])

    def test_a_longer_count_of_your_years_anywhere_in_the_letter_passes(self) -> None:
        for longer in (
            "I have six years of commercial experience and a habit of writing things down.",
            "I've built sites for 6 years.",
            "My six-year career has been in charities and shops.",
            "I bring twenty-five years of experience.",
            "I've built sites since 2020.",
            "I have worked in agencies for over a decade.",
            "I have two years of experience, all of it in one team.",  # the whole career is that long
        ):
            with self.subTest(longer):
                self.assertEqual(self.fails(self.OPENING, longer), [])
        self.assertEqual(len(self.fails(self.OPENING, "The company has traded for ten years.")), 1)
        self.assertEqual(len(self.fails(self.OPENING, "I have one year of experience in support.")), 1)

    def test_a_count_the_evidence_gives_as_years_of_experience_passes(self) -> None:
        openings = (
            "I've spent six years building websites for charities.",
            "For six years I've built websites for charities.",
            "I've spent six years in frontend, and my latest work was a booking site.",
        )
        for evidence in (
            "Developer with six years of commercial experience and a background in design.",
            "- Years of professional experience: 6",
            "- **Years of experience:** six, all in web work",
        ):
            for text in openings:
                with self.subTest(text, evidence=evidence):
                    self.assertEqual(self.fails(text, evidence=evidence), [])
            with self.subTest(evidence):  # it only ever passes a sentence, and is never quoted
                self.assertEqual(self.fails(self.OPENING, evidence=evidence), self.fails(self.OPENING))
                self.assertEqual(len(self.fails(self.OPENING, evidence=evidence)), 1)
        for text in openings:
            self.assertEqual(len(self.fails(text, evidence="Six years at Acme.")), 1)

    def test_other_uses_of_years_in_an_opening_pass(self) -> None:
        for text in (
            "I have two years of commercial experience at Acme.",
            "I'm a developer with two years' experience, and I'd like the platform role.",
            "I admire how Northwind grew over the last two years.",
            "I build client sites, and Northwind grew over the last two years.",
            "Your product has changed a lot over the last two years, and I'd like to help.",
            "I noticed Northwind opened three offices in the last two years.",
            "I see Northwind doubled its range over the last two years.",
            "I like Northwind growing its range over the last two years.",
            "I've spent the last two years caring for a parent.",
            "I spent two years away from work.",
            "I've worked at Acme for two years.",  # these two are missed on purpose
            "After two years building sites at Acme, I'd like the platform role.",
            "I read that your founder spent two years at Contoso.",
            "I've followed your work for the last two years.",
            "For the last two years I've used your editor every day.",
            "I spent two years on a degree.",
            "I've just finished two years of a computing course.",
            "For the last two years I've studied at a university.",
            "I have worked for two years with React and other tools.",
            "I wrote a two-year roadmap for the platform.",
            "I know the company's ten years of open releases well.",
            "I moved a five-year-old codebase to a newer framework.",
            "I cut the build time by half in two years.",
        ):
            with self.subTest(text):
                self.assertEqual([f for f in self.fails(text) if "how long one job" in f], [])

    def test_only_the_first_paragraph_of_a_letter_is_judged(self) -> None:
        self.assertEqual(self.fails("I'm a web developer applying for the platform role.", self.OPENING), [])
        self.assertEqual(self.fails(self.OPENING, name="Sam Lee - Northwind.html"), [])
        self.assertEqual(self.fails(), [])


class WhatALetterSaysYouLack(unittest.TestCase):
    """A letter that says what its writer lacks is a warning, never a failure, and only in plain first-person words."""

    LACKS = (
        "I haven't led a crew, but I've trained two apprentices.",
        "I haven\u2019t yet run a kitchen where people can order at any time.",
        "I have not yet held a budget.",
        "Nor have I worked on a programme of 60 sites.",
        "I've never worked in a hospice.",
        "I have no experience of renal care.",
        "I have only limited commercial experience.",
        "I don't have a teaching qualification.",
        "I have never used a till.",
        "Although I lack a degree, I learn quickly.",
        "I'm not yet qualified as a buyer.",
        "The nearest I've come to that is a school kitchen.",
        "I've never led a crew, which your advert asks for.",
        "I don't have a practising licence.",
        "I'm not registered as a nurse.",
        "I haven't led a crew, but I have run jobs without a supervisor.",
        "I've never led a crew, but I trained two apprentices who now work alone.",
        "I haven't led a crew but I have run jobs without a supervisor.",
        "I've never led a crew and have worked alone since 2019.",
        "I have no experience of renal care; I trained the staff who give it.",
    )
    LIMITS_AND_STRENGTHS = (
        "It isn't in use yet, so no passenger has used it.",
        "The app is waiting for sign-off, so I haven't used it with travellers.",
        "The scanners came in the same year, so I can't say how much was the talks.",
        "I haven't measured the effect.",
        "The network operator has not connected the supply.",
        "I haven't missed a deadline in nine years.",
        "I have not had a complaint.",
        "I haven't had any complaints.",
        "I haven't used the app with travellers yet.",
        "I have no gaps in my training.",
        "I don't have to explain my training to new starters.",
        "I have nine years against the five you ask for.",
        "I've never led a project that ran late.",
        "I haven't run a shift without a handover.",
        "I've never led a project that ran late, but I have seen one.",
        "I have no doubt that rotas matter.",
        "I trained two apprentices, in a team of six led by another electrician.",
        "The nearest station to the depot was closed.",
        "You have not yet chosen a system.",
    )

    def said(self, sentence: str, advert: str = "", name: str = "Alex - Cover letter (Acme)") -> Any:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / f"{name}.html"
            page.write_text(f"<body><p>{html.escape(sentence)}</p></body>", encoding="utf-8")
            return verify_claims.check_file(page, "", advert, [])

    def test_a_sentence_that_says_what_you_lack_is_a_warning_with_the_words(self) -> None:
        for sentence in self.LACKS:
            with self.subTest(sentence):
                fails, warns = self.said(sentence)
                self.assertEqual(fails, [])
                self.assertEqual(len(warns), 1, warns)
                self.assertIn("says what you lack", warns[0])
        self.assertIn("haven't led a crew", self.said(self.LACKS[0])[1][0])

    def test_a_limit_on_a_piece_of_work_a_strength_and_the_employer_pass(self) -> None:
        for sentence in self.LIMITS_AND_STRENGTHS:
            with self.subTest(sentence):
                self.assertEqual(self.said(sentence), ([], []))

    def test_a_cv_is_not_read_for_it(self) -> None:
        self.assertEqual(self.said(self.LACKS[0], name="Alex - Acme"), ([], []))

    def test_nothing_in_the_advert_or_your_notes_silences_it(self) -> None:
        for sentence, advert in (
            (self.LACKS[0], "You will address gaps in our test coverage."),
            ("I don't have a practising licence.", "You must hold a driving licence."),
            ("I'm not registered as a nurse.", "Register your interest today."),
            (self.LACKS[0], "If you don't meet every requirement, tell us why you would still be right."),
        ):
            with self.subTest(advert):
                self.assertEqual(len(self.said(sentence, advert)[1]), 1)
        self.assertIn("unless the advert or your notes ask for it", self.said(self.LACKS[0])[1][0])


class Command(unittest.TestCase):
    """The claim check alone, as check --claims runs it."""

    def test_the_report_is_on_stdout_and_nothing_else_is(self) -> None:
        import contextlib
        import io
        import os
        from unittest import mock

        from rolecrawl import check_docs, verify_claims

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(check_docs, "find", return_value=Path("Acme, Engineer, Remote")),
            mock.patch.object(verify_claims, "check_folder", return_value={"CV.html": (["9 years of Rust"], [])}),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            verify_claims.check_roles(["Acme"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("9 years of Rust", out.getvalue())
        self.assertEqual(err.getvalue(), "")
