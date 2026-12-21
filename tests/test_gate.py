"""Tests for gate.py: which adverts pass the rules before Claude sees them."""

from __future__ import annotations

import unittest

from rolecrawl.gate import Rules, gate, where_doubt

from .support import CFG, GOLDEN, listing


class GoldenGate(unittest.TestCase):
    """Each golden advert passes or drops at the gate as recorded."""

    def test_every_golden_advert_passes_or_drops_as_recorded(self) -> None:
        for case in GOLDEN:
            job = dict(case["job"])
            with self.subTest(f"{job['co']}, {job['title']}"):
                passed, dropped = gate([job], CFG, set(), set())
                got = "pass" if passed else "drop"
                self.assertEqual(got, case["expect_gate"], f"dropped for: {next(iter(dropped), '')}")


class GateRules(unittest.TestCase):
    def test_hybrid_tag_with_remote_advert_passes(self) -> None:
        job = listing(loc="United Kingdom (Hybrid)", text="This role is remote, built with React.")
        self.assertTrue(gate([job], CFG, set(), set())[0])

    def test_hybrid_without_remote_wording_drops(self) -> None:
        job = listing(loc="London Office (Hybrid)", text="Three days a week in our London office. React.")
        self.assertEqual(gate([job], CFG, set(), set())[1], {"not remote": 1})

    def test_hybrid_in_reach_passes_with_few_enough_office_days(self) -> None:
        cfg = CFG | {"work_setup": ["remote", "hybrid"], "commutable": ["London"], "office_days_max": 2}
        two = listing(loc="London Office (Hybrid)", text="Two days a week in the office. React.")
        three = listing(loc="London Office (Hybrid)", text="Three days a week in our London office. React.")
        far = listing(loc="Leeds (Hybrid)", text="Two days a week in the office. React.")
        self.assertTrue(gate([two], cfg, set(), set())[0])
        self.assertEqual(gate([three], cfg, set(), set())[1], {"too many office days": 1})
        self.assertFalse(gate([far], cfg, set(), set())[0])  # not a place you named

    def test_office_only_drops_remote_roles_and_far_offices(self) -> None:
        cfg = CFG | {"work_setup": ["on-site"], "commutable": ["Leeds", "York"]}
        self.assertTrue(gate([listing(loc="Leeds, UK (On-site)", text="React.")], cfg, set(), set())[0])
        self.assertEqual(gate([listing()], cfg, set(), set())[1], {"not in reach": 1})
        hybrid = listing(loc="York (Hybrid)", text="React.")
        self.assertEqual(gate([hybrid], cfg, set(), set())[1], {"not in reach": 1})  # hybrid wasn't picked

    def test_office_days_are_read_from_the_advert(self) -> None:
        from rolecrawl.gate import office_days

        for text, days in [
            ("We work 3 days a week in the office.", 3),
            ("In the office two days per week, remote otherwise.", 2),
            ("2-3 days per week on site", 2),
            ("Fully remote, meet up twice a year.", None),
        ]:
            with self.subTest(text):
                self.assertEqual(office_days(text), days)

    def test_seen_listing_is_skipped_unless_edited(self) -> None:
        job = listing()
        self.assertEqual(gate([dict(job)], CFG, {job["url"]}, set())[1], {"already seen": 1})
        self.assertTrue(gate([dict(job, edited=True)], CFG, {job["url"]}, set())[0])

    def test_remote_in_another_country_drops(self) -> None:
        for loc in [
            "France (remote)",
            "EU; Berlin Office (Remote)",
            "Remote (Ontario)",
            "New York City, NY (Remote)",
            "Bucharest, ro (Remote)",
        ]:
            with self.subTest(loc):
                passed, dropped = gate([listing(loc=loc)], CFG, set(), set())
                self.assertEqual(passed, [])
                # Named outside your region ("New York") or remote only somewhere else ("France (remote)").
                self.assertIn(next(iter(dropped)), ("remote elsewhere", "location"))

    def test_remote_anywhere_or_uk_passes(self) -> None:
        for loc in [
            "Remote",
            "Remote (None)",
            "Remote job (Remote)",
            "Any Location / Remote",
            "Kyiv, Ukraine; Global (Remote)",
            "London, UK (Home Based/Remote)",
            "Remote - Europe Timezone",
            "(Remote)",
            "(remote)",
        ]:
            with self.subTest(loc):
                self.assertTrue(gate([listing(loc=loc)], CFG, set(), set())[0])

    def test_a_listing_with_no_location_drops_for_location(self) -> None:
        self.assertEqual(gate([listing(loc="")], CFG, set(), set())[1], {"location": 1})

    def test_solid_experience_is_not_the_solid_framework(self) -> None:
        job = listing(text="Solid experience with React and TypeScript. Fully remote. SQL a must.")
        passed, _ = gate([job], CFG, set(), set())
        self.assertEqual(passed[0]["off_stack"], ["SQL"])


class RestrictedElsewhere(unittest.TestCase):
    """Adverts whose location says remote while the text limits the role to somewhere else."""

    def drops(self, text: str, cfg: dict[str, object] = CFG) -> dict[str, int]:
        return gate([listing(loc="Remote", text=f"{text} Remote. React.")], cfg, set(), set())[1]

    def test_wording_that_limits_the_role_to_another_country_drops(self) -> None:
        for text in [
            "Location: Fully Remote (US)",
            "US citizen/visa only.",
            "Applicants must be authorized to work in the United States.",
            "Work from anywhere in the Continental U.S.",
            "We keep PST hours.",
            "This role is open to candidates based in the United States only.",
            "Remote if you are located in the USA and reside in one of these states.",
            "Remote (India)",
        ]:
            with self.subTest(text):
                self.assertEqual(self.drops(text), {"restricted elsewhere": 1})

    def test_eu_residence_drops_only_when_home_is_outside_the_eu(self) -> None:
        text = "You must be able to live and work in the EU, we don't offer immigration support."
        self.assertEqual(self.drops(text), {"restricted elsewhere": 1})
        self.assertEqual(self.drops(text, CFG | {"country": "Ireland"}), {})

    def test_a_sentence_that_also_names_your_place_passes(self) -> None:
        for text in [
            "We're open to candidates based in Europe and the US.",
            "You must be eligible to work in the EU or the UK.",
            "Must be based in the U.S. or the UK.",
        ]:
            with self.subTest(text):
                self.assertEqual(self.drops(text), {})

    def test_a_company_that_is_only_based_abroad_passes(self) -> None:
        for text in [
            "Flexible time off in the US, generous entitlement in other countries.",
            "Our US-based team is growing. 401(k) for US staff.",
            "Come and join us in building the future.",
            "Charge an EV in the cheapest hours.",  # "est hours" inside a word isn't a US time zone
        ]:
            with self.subTest(text):
                self.assertEqual(self.drops(text), {})

    def test_someone_in_the_us_keeps_us_only_roles(self) -> None:
        cfg = CFG | {"country": "United States"}
        self.assertEqual(self.drops("Applicants must be authorized to work in the United States.", cfg), {})


class WhereDoubt(unittest.TestCase):
    """A location that names no place passes, and carries any sign that the employer hires elsewhere."""

    def test_employer_address_abroad_flags_but_never_drops(self) -> None:
        job = listing(loc="Remote (Remote)", text="React. Fully remote.", based="United States")
        passed, dropped = gate([job], CFG, set(), set())
        self.assertEqual(dropped, {})
        self.assertIn("United States", passed[0]["where_doubt"])

    def test_us_pension_flags_a_bare_remote_location(self) -> None:
        job = listing(loc="Remote", text="React. Fully remote. Benefits: 401(k) match.")
        self.assertIn("401(k)", where_doubt(job, Rules(CFG)))

    def test_no_doubt_when_the_location_names_your_country(self) -> None:
        job = listing(text="React. Fully remote. 401(k) for US staff.", based="United States")
        self.assertEqual(where_doubt(job, Rules(CFG)), "")
