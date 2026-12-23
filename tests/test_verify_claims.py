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
        self.assertEqual(self.ruled("I have not used Zebra yet.", skip_if_gap=True), ([], []))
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
        self.assertEqual(warns, [])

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


class LengthOfExperience(unittest.TestCase):
    """A letter that says how long one job lasted gives the whole length of experience too, when the evidence does."""

    SIX = "- Years of professional experience: 6, all in web work\n"

    def fails(self, text: str, evidence: str = SIX, name: str = "Sam Lee - Cover letter (Northwind).html") -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / name
            page.write_text(f"<p>{html.escape(text)}</p>", encoding="utf-8")
            return verify_claims.check_file(page, evidence, "", [], "Northwind")[0]

    def test_a_letter_that_gives_only_the_length_of_one_job_fails(self) -> None:
        for text in (
            "For the last two years I've built client sites at Acme.",
            "For the past 2 years, I have built client sites.",
            "For two years I have built client sites.",
            "For over two years now, I\u2019ve built client sites.",
            "Over the last two years I built client sites.",
            "I've built client sites at Acme for the last two years, and your editor is close to that work.",
            "I've built client sites for two years.",
            "I've spent the last two years building client sites.",
            "I'm applying for your platform role after two years at Acme.",
            "My two years at Acme taught me to write things down.",
            "I have two years of experience at Acme.",
            "In my one year at Acme I rebuilt the booking pages.",
            "I build client sites. After 2 years at a charity, I know how to work with a small budget.",
        ):
            with self.subTest(text):
                found = self.fails(text)
                self.assertEqual(len(found), 1, found)
                self.assertIn("never the 6 years of experience your evidence gives", found[0])

    def test_a_letter_that_gives_the_total_too_passes(self) -> None:
        for total in (
            "I have six years of experience.",
            "I've built sites for 6 years.",
            "In a six-year career I've worked for charities and shops.",
            "I bring more than five years of experience.",
            "I bring nearly seven years of experience.",
            "I've built sites since 2020.",
        ):
            with self.subTest(total):
                self.assertEqual(self.fails(f"{total} For the last two years I've built client sites at Acme."), [])
        evidence = "Years of experience: 25"
        self.assertEqual(self.fails("I have twenty-five years of experience, two years at Acme.", evidence), [])
        self.assertEqual(self.fails("I spent two years at Acme, after a decade of agency work.", evidence), [])
        self.assertEqual(len(self.fails("I spent two years at Acme.", evidence)), 1)

    def test_a_length_that_is_the_total_passes(self) -> None:
        self.assertEqual(self.fails("For the last six years I've built client sites at Acme."), [])
        self.assertEqual(self.fails("For the last two years I've built sites.", "Years of experience: 2"), [])

    def test_other_uses_of_years_pass(self) -> None:
        for text in (
            "I wrote a two-year roadmap for the platform.",
            "I know the company's ten years of open releases well.",
            "I moved a five-year-old codebase to a newer framework.",
            "I cut the build time by half in two years.",
            "I replaced a report that had run for two years.",
            "I kept the site free of faults for two years.",
            "I agreed a budget for two years.",
            "I've followed your work for two years.",
            "For the last two years I've used your editor every day.",
            "Your team has changed a lot in the last two years, and I'd like to help.",
            "I read that your founder spent two years at Contoso.",
            "I studied for two years at a college.",
            "I kept the service up for two years at least.",
            "I build client sites, and the work at Acme is the closest to yours.",
        ):
            with self.subTest(text):
                self.assertEqual(self.fails(text), [])

    STRETCH = "For the last two years I've built client sites at Acme."

    def test_a_total_is_read_only_where_the_evidence_states_it_plainly(self) -> None:
        for evidence in (
            "- Years of professional experience: 6",
            "- **Years of experience:** six (since 2020)",
            "| Years of commercial experience | 6+ |",
            "Years of experience: over 6 years in web work",
            "Web developer with six years of commercial experience.",
            "Six years' experience",
            "I have over 6 years of professional experience, mostly for charities.",
            "Six years of experience.\nMore than 6 years of professional experience.",
            "Years of experience: 6\nThree years of experience.",  # the line that states it wins
        ):
            with self.subTest(evidence):
                self.assertEqual(len(self.fails(self.STRETCH, evidence)), 1)

    def test_no_plain_total_passes(self) -> None:
        for evidence in (
            "",
            "Acme, March 2024 to now. Contoso, June 2020 to February 2024.",
            "Six years of experience with spreadsheets.",
            "Ten years of experience in teaching.",
            "Ten years of experience teaching maths.",
            "Mentored a developer with six years of experience.",
            "The team had 40 years of combined experience.",
            "Six years of experience. Four years of professional experience.",  # which one?
            "Years of professional experience: 10 in teaching, 1 in web work",
            "Years of professional experience: 10 in teaching, new to web work",
            "Years of professional experience: less than 3",
            "Years of professional experience: 5-6",
            "Years of professional experience: [number, and in what]",
        ):
            with self.subTest(evidence):
                self.assertEqual(self.fails(self.STRETCH, evidence), [])

    def test_a_cv_may_give_the_length_of_one_job(self) -> None:
        self.assertEqual(self.fails("I spent two years at Acme.", name="Sam Lee - Northwind.html"), [])

    def test_a_total_on_a_line_of_the_master_cv_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "Evidence.md").write_text("Built client sites at Acme.\n", encoding="utf-8")
            (folder / "CV.html").write_text(
                "<ul><li>Six years of commercial experience</li><li>Based in Leeds</li></ul>", encoding="utf-8"
            )
            with (
                mock.patch.object(verify_claims, "EVIDENCE", folder / "Evidence.md"),
                mock.patch.object(verify_claims, "MASTER", folder / "CV.html"),
            ):
                supported = verify_claims.sources(folder)[0]
        self.assertEqual(len(self.fails(self.STRETCH, supported)), 1)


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
