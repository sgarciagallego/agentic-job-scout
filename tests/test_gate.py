"""Tests for gate.py: which adverts pass the rules before Claude sees them."""

from __future__ import annotations

import unittest

from agentic_job_scout.gate import gate

from .support import CFG, GOLDEN, listing


class GoldenGate(unittest.TestCase):
    """Each golden advert passes or drops at the gate as recorded."""

    def test_golden_cases(self) -> None:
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
        from agentic_job_scout.gate import office_days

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
        ]:
            with self.subTest(loc):
                self.assertTrue(gate([listing(loc=loc)], CFG, set(), set())[0])

    def test_solid_experience_is_not_the_solid_framework(self) -> None:
        job = listing(text="Solid experience with React and TypeScript. Fully remote. SQL a must.")
        passed, _ = gate([job], CFG, set(), set())
        self.assertEqual(passed[0]["off_stack"], ["SQL"])
