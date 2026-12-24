"""Tests for gate.py: which adverts pass the rules before Claude sees them."""

from __future__ import annotations

import itertools
import json
import re
import time
import unittest
from collections.abc import Callable
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import files, reasons
from rolecrawl.gate import (
    Broken,
    Rules,
    broken,
    drop_reason,
    first_broken,
    gate,
    open_to_you,
    requirements,
    where_doubt,
)
from rolecrawl.settings import title_matcher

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

    def test_the_tutorial_gives_the_numbers_its_own_run_prints(self) -> None:
        page = (files.ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
        passed, dropped = gate([dict(case["job"]) for case in GOLDEN], CFG, set(), set())
        self.assertIn(f"{len(passed)} of the {len(GOLDEN)} pass", page)
        self.assertIn(f"would review these {len(passed)},", page)
        rules = {rule: int(n) for n, rule in re.findall(r'(\d+) "rule": "([^"]+)"', page)}
        self.assertEqual(rules, dropped)
        without_floor, _ = gate([dict(case["job"]) for case in GOLDEN], CFG | {"salary_floor": 0}, set(), set())
        self.assertIn(f"This time {len(without_floor)} adverts pass", page)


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
            "Remote (Alberta)",
            "Remote (Ontario)",
            "New York City, NY (Remote)",
            "Bucharest, Romania (Remote)",
        ]:
            with self.subTest(loc):
                passed, dropped = gate([listing(loc=loc)], CFG, set(), set())
                self.assertEqual(passed, [])
                # Named outside your region ("New York") or remote only somewhere else ("France (remote)").
                self.assertIn(next(iter(dropped)), ("remote elsewhere", "location"))

    def test_a_remote_place_rolecrawl_does_not_know_passes_with_a_doubt(self) -> None:
        for loc in ["Bucharest, ro (Remote)", "Leeds (Remote)", "Acme Payroll | Engineer | REMOTE"]:
            with self.subTest(loc):
                passed, _ = gate([listing(loc=loc)], CFG, set(), set())
                self.assertIn("cannot tell which country", passed[0]["where_doubt"])

    def test_your_own_town_raises_no_doubt(self) -> None:
        self.assertEqual(where_doubt(listing(loc="Leeds (Remote)"), Rules(CFG | {"home": "Leeds"})), "")

    def test_a_list_of_your_own_replaces_the_built_in_places(self) -> None:
        cfg = CFG | {"locations_ok": ["Galway", "Remote"]}
        for loc in ["Remote", "Galway (Remote)"]:
            with self.subTest(loc):
                passed, _ = gate([listing(loc=loc)], cfg, set(), set())
                self.assertEqual(passed[0]["where_doubt"], "")
        for loc in ["Remote, Ireland", "Leeds (Remote)", "United Kingdom (Remote)", "Acme | Engineer | REMOTE"]:
            with self.subTest(loc):
                self.assertEqual(gate([listing(loc=loc)], cfg, set(), set())[1], {"remote elsewhere": 1})

    def test_a_list_of_your_own_keeps_every_built_in_name_in_the_text_rule(self) -> None:
        cfg = CFG | {"country": "Canada", "currency": "", "salary_floor": 0, "locations_ok": ["Canada", "Remote"]}
        job = listing(loc="Canada (Remote)", text="React. Remote. You must be based in London.")
        self.assertEqual(gate([job], cfg, set(), set())[1], {"restricted elsewhere": 1})
        us = CFG | {"country": "United States", "currency": "", "locations_ok": ["Ohio", "Remote"]}
        job = listing(loc="Remote, Ohio", based="Germany")
        self.assertIn("Germany", where_doubt(job, Rules(us)))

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


# What the gate gives each golden advert today: the first rule broken (None for a pass), then the
# off_stack, years and where_doubt it leaves on the listing ("-" where it sets none).
GOLDEN_GATE: dict[str, tuple[str | None, object, object, object]] = {
    "Save My Exams": (None, [], None, ""),
    "Bjak": (None, [], None, ""),
    "micro1": (None, [], None, ""),
    "wayflyer": (None, [], 5, ""),
    "Newsweek": (None, [], None, ""),
    "givedirectly": ("missing a must-mention word", "-", "-", "-"),
    "Civica": (None, ["Angular"], None, ""),
    "Reedsy": ("missing a must-mention word", "-", "-", "-"),
    "plentific": (
        None,
        ["Django"],
        8,
        "the location names another country or region, and only the advert's text says people in yours can apply",
    ),
    "Much Better Adventures": (None, [], None, ""),
    "Codekeeper": (None, [], 5, ""),
    "webstacks": ("remote elsewhere", "-", "-", "-"),
    "bjakcareer": (None, [], None, ""),
    "clickhouse": (None, [], 6, ""),
    "burnt": (None, [], None, ""),
    "Canonical": ("pay under floor", "-", "-", "-"),
    "tether": ("remote elsewhere", "-", "-", "-"),
    "Global {M}": ("restricted elsewhere", "-", "-", "-"),
    "gridverify": (None, [], 5, "the job board gives the employer's place as United States"),
    "rarecandy": (None, [], 5, "the benefits include a 401(k), a US pension"),
}

LONG_WITHOUT_REACT = "We build web apps with TypeScript. Fully remote within the UK. " * 6
NEAR_LONDON = CFG | {"work_setup": ["remote", "hybrid"], "commutable": ["London"], "office_days_max": 2}
OFFICE_ONLY = CFG | {"work_setup": ["on-site"], "commutable": ["Leeds"]}
# One listing for each hard rule, breaking that rule alone, with the settings it needs.
ONE_RULE: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    ("title", {"title": "Backend Engineer"}, CFG),
    (
        "too many office days",
        {"loc": "London Office (Hybrid)", "text": "Three days a week in our London office. React."},
        NEAR_LONDON,
    ),
    ("not in reach", {}, OFFICE_ONLY),
    ("location", {"loc": ""}, CFG),
    ("remote elsewhere", {"loc": "France (remote)"}, CFG),
    ("not remote", {"loc": "London Office (Hybrid)", "text": "Three days a week in our London office. React."}, CFG),
    ("employment type", {"employment": "Contract"}, CFG),
    ("restricted elsewhere", {"text": "US citizen/visa only. Remote. React."}, CFG),
    ("missing a must-mention word", {"text": LONG_WITHOUT_REACT}, CFG),
    ("pay under floor", {"pay": "£40,000"}, CFG),
    ("off-stack must-haves", {"text": "Fully remote. React. Must have Python and Ruby experience."}, CFG),
]


def set_fields(j: dict[str, Any]) -> dict[str, Any]:
    """The fields the gate may add to a listing, as they are on it."""
    return {k: j[k] for k in ("off_stack", "years", "age", "strengths", "score", "where_doubt") if k in j}


class GateCharacterisation(unittest.TestCase):
    """What an ordinary run's gate keeps, drops, logs and sets on each listing, pinned before a refactor."""

    def test_each_rule_broken_alone_drops_with_its_own_reason(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            with self.subTest(rule):
                self.assertEqual(drop_reason(listing(**overrides), Rules(cfg)), rule)
                self.assertEqual(gate([listing(**overrides)], cfg, set(), set()), ([], {rule: 1}))

    def test_the_first_rule_broken_wins_when_several_are(self) -> None:
        for first, overrides in [
            ("title", {"title": "Backend Engineer", "loc": "", "pay": "£40,000"}),
            ("location", {"loc": "", "employment": "Contract", "pay": "£40,000"}),
            ("employment type", {"employment": "Contract", "text": "US citizen/visa only. Remote. React."}),
            ("restricted elsewhere", {"text": "US citizen/visa only. Remote. React.", "pay": "£40,000"}),
            ("missing a must-mention word", {"text": LONG_WITHOUT_REACT, "pay": "£40,000"}),
            ("pay under floor", {"pay": "£40,000", "text": "Fully remote. React. Must have Python and Ruby."}),
        ]:
            with self.subTest(first):
                self.assertEqual(gate([listing(**overrides)], CFG, set(), set())[1], {first: 1})

    def test_a_passing_listing_gets_its_requirements_rank_and_doubt(self) -> None:
        job = listing(text="Fully remote. React. Must have SQL. 4 years of React. SEO and TypeScript.")
        passed, dropped = gate([job], CFG, set(), set())
        self.assertEqual((passed, dropped), ([job], {}))
        self.assertEqual(
            set_fields(job),
            {
                "off_stack": ["SQL"],
                "years": 4,
                "age": None,
                "strengths": [r"(?:(?<!\w)seo(?!\w)|(?<!\w)core[\s-]?web", r"(?<!\w)typescript(?!\w)"],
                "score": 1,
                "where_doubt": "",
            },
        )

    def test_a_listing_dropped_before_the_stack_rule_gets_no_fields(self) -> None:
        for rule, overrides, cfg in ONE_RULE[:-1]:
            with self.subTest(rule):
                job = listing(**overrides)
                gate([job], cfg, set(), set())
                self.assertEqual(set_fields(job), {})

    def test_a_listing_dropped_for_the_stack_rule_gets_its_off_stack_terms(self) -> None:
        job = listing(text="Fully remote. React. Must have Python and Ruby experience.")
        gate([job], CFG, set(), set())
        # years is set beside off_stack now (gate.requirements sets both); nothing reads a dropped listing's years.
        self.assertEqual(set_fields(job), {"off_stack": ["Python", "Ruby"], "years": None})

    def test_the_discard_log_has_one_line_per_drop_but_not_for_seen_ones(self) -> None:
        log: list[dict[str, Any]] = []
        seen = listing(url="https://example.com/seen")
        far = listing(url="https://example.com/far", loc="France (remote)")
        gate([seen, far, listing()], CFG, {seen["url"]}, set(), log)
        self.assertEqual(
            log,
            [
                {
                    "rule": "remote elsewhere",
                    "src": "ashby",
                    "co": "Acme",
                    "title": "Frontend Engineer",
                    "loc": "France (remote)",
                    "url": "https://example.com/far",
                    "matched": [{"by": "remote elsewhere", "setting": "", "words": ["France (remote)"]}],
                }
            ],
        )

    def test_every_golden_advert_gives_its_pinned_reason_and_fields(self) -> None:
        self.assertEqual(sorted(GOLDEN_GATE), sorted(case["job"]["co"] for case in GOLDEN))
        for case in GOLDEN:
            job = dict(case["job"])
            with self.subTest(job["co"]):
                _, dropped = gate([job], CFG, set(), set())
                got = (
                    next(iter(dropped), None),
                    job.get("off_stack", "-"),
                    job.get("years", "-"),
                    job.get("where_doubt", "-"),
                )
                self.assertEqual(got, GOLDEN_GATE[job["co"]])
                self.assertEqual(drop_reason(dict(case["job"]), Rules(CFG)), GOLDEN_GATE[job["co"]][0])


LOCATION_RULES = {"too many office days", "not in reach", "location", "remote elsewhere", "not remote"}


class GateForOneAdvert(unittest.TestCase):
    """The gate for an advert added by hand: requirements whatever rule breaks, and no location rules without one."""

    def test_requirements_are_set_whatever_rule_the_listing_breaks(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            with self.subTest(rule):
                job = listing(**overrides)
                job["text"] += " Must have Python. 3+ years of experience."
                self.assertEqual(drop_reason(job, Rules(cfg)), rule)
                requirements(job, Rules(cfg))
                self.assertIn("Python", job["off_stack"])
                self.assertEqual(job["years"], 3)

    def test_requirements_are_set_when_the_title_rule_broke_first(self) -> None:
        job = listing(title="Backend Engineer", text="Fully remote. React. Must have Python and SQL. 5+ years.")
        rules = Rules(CFG)
        self.assertEqual(drop_reason(job, rules), "title")
        requirements(job, rules)
        self.assertEqual((job["off_stack"], job["years"]), (["Python", "SQL"], 5))

    def test_without_the_location_check_each_location_rule_is_skipped(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            if rule in LOCATION_RULES:
                with self.subTest(rule):
                    self.assertIsNone(drop_reason(listing(**overrides), Rules(cfg), check_location=False))

    def test_without_the_location_check_every_other_rule_still_drops(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            if rule not in LOCATION_RULES:
                with self.subTest(rule):
                    job = listing(loc="", **overrides)
                    self.assertEqual(drop_reason(job, Rules(cfg), check_location=False), rule)

    def test_an_advert_with_no_location_passes_without_the_location_check(self) -> None:
        job = listing(loc="")
        self.assertEqual(drop_reason(dict(job), Rules(CFG)), "location")
        self.assertIsNone(drop_reason(job, Rules(CFG), check_location=False))
        self.assertEqual((job["off_stack"], job["years"]), ([], None))

    def test_the_first_rule_after_the_location_rules_still_wins_in_order(self) -> None:
        job = listing(loc="France (remote)", employment="Contract", pay="£40,000")
        self.assertEqual(drop_reason(dict(job), Rules(CFG)), "remote elsewhere")
        self.assertEqual(drop_reason(job, Rules(CFG), check_location=False), "employment type")


class EverythingThatMatched(unittest.TestCase):
    """Beside the first rule broken, every other one, with the setting and the entry of yours behind each."""

    # What each listing of ONE_RULE breaks its rule through.
    SETTINGS: ClassVar[dict[str, tuple[str, tuple[str, ...]]]] = {
        "title": ("job_titles", ()),
        "too many office days": ("office_days_max", ("3",)),
        "not in reach": ("work_setup", ("remote",)),
        "location": ("", ()),
        "remote elsewhere": ("", ("France (remote)",)),
        "not remote": ("work_setup", ("hybrid",)),
        "employment type": ("employment_types", ("contract",)),
        "restricted elsewhere": ("", ("US citizen/visa only",)),
        "missing a must-mention word": ("advert_must_mention", ()),
        "pay under floor": ("salary_floor", ("£40,000",)),
        "off-stack must-haves": ("off_stack_must_haves", ("Python", "Ruby")),
    }

    def matched(self, over: dict[str, Any] | None = None, **fields: Any) -> list[tuple[str, tuple[str, ...]]]:
        return [(b.setting, b.words) for b in broken(listing(**fields), Rules(CFG | (over or {})))]

    def test_each_rule_broken_alone_names_its_setting_and_what_matched(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            with self.subTest(rule):
                found = broken(listing(**overrides), Rules(cfg | {"title_exclude": []}))
                self.assertEqual(found[0], Broken(rule, *self.SETTINGS[rule]))
                self.assertEqual({b.rule for b in found}, {rule})

    def test_the_entry_is_named_as_you_wrote_it_and_in_both_lists_that_have_it(self) -> None:
        both = {"title_exclude": ["platform*", "Junior"], "core_title_exclude": ["junior", "intern"]}
        # The narrower list applies to a core title. The wide one has "platform*" too, which this title may hold.
        self.assertEqual(
            self.matched(both, title="Junior Frontend Platform Engineer"),
            [("core_title_exclude", ("junior",)), ("title_exclude", ("junior",))],
        )
        self.assertEqual(self.matched(both, title="Software Engineer, Platforms"), [("title_exclude", ("platform*",))])

    def test_every_entry_that_matches_is_named(self) -> None:
        self.assertEqual(
            self.matched({"title_exclude": ["lead", "data", "qa"]}, title="Lead Software Engineer, Data"),
            [("title_exclude", ("lead", "data")), ("core_title_exclude", ("lead",))],
        )

    def test_a_list_given_as_plain_text_is_one_entry(self) -> None:
        self.assertEqual(
            self.matched({"title_exclude": "junior", "core_title_exclude": []}, title="Junior Software Engineer"),
            [("title_exclude", ("junior",))],
        )

    def test_the_rules_after_the_first_are_named_too_in_their_order(self) -> None:
        found = broken(
            listing(title="Junior Software Engineer", loc="New York, NY", employment="Contract", pay="£40,000"),
            Rules(CFG),
        )
        rules = list(dict.fromkeys(b.rule for b in found))
        self.assertEqual(rules, ["title", "location", "employment type", "pay under floor"])

    def test_a_title_that_is_none_of_yours_names_the_other_rules_too(self) -> None:
        self.assertEqual(
            self.matched(title="Office Manager", loc="", pay="£20,000"),
            [
                ("job_titles", ()),
                ("title_exclude", ("manager*",)),
                ("core_title_exclude", ("manager*",)),
                ("", ()),
                ("salary_floor", ("£20,000",)),
            ],
        )

    def test_a_run_reads_no_more_of_an_advert_than_its_first_broken_rule_needs(self) -> None:
        from rolecrawl import gate as module

        with mock.patch.object(module, "advert_pay") as pay, mock.patch.object(module, "location_reason") as place:
            found = first_broken(listing(title="Office Manager", pay="£20,000"), Rules(CFG))
        self.assertEqual(found, [Broken("title", "job_titles")])
        pay.assert_not_called()
        place.assert_not_called()

    def test_a_place_names_the_list_that_would_let_it_through(self) -> None:
        near = {"work_setup": ["remote", "hybrid"], "commutable": ["London"], "office_days_max": 2}
        blocked = {"locations_blocked": ["Berlin", "Texas"]}
        office = "Two days a week in the office. React."
        for over, loc, text, matched in (
            ({}, "New York, NY", "Fully remote. React.", [("", ("New York, NY",))]),
            ({}, "France (remote)", "React.", [("", ("France (remote)",))]),
            (near, "Leeds (Hybrid)", office, [("commutable", ("Leeds (Hybrid)",))]),
            (near, "Leeds (Hybrid)", "3 days a week in the office.", [
                ("commutable", ("Leeds (Hybrid)",)), ("office_days_max", ("3",)),
            ]),
            (near, "Leeds (On-site)", "React.", [("work_setup", ("on-site",)), ("commutable", ("Leeds (On-site)",))]),
            (near, "London (On-site)", "React.", [("work_setup", ("on-site",))]),
            (near, "Leeds", "React.", [("commutable", ("Leeds",))]),
            ({"commutable": ["London"]}, "London", "React.", [("work_setup", ())]),
            ({}, "Leeds", "React.", [("work_setup", ()), ("commutable", ("Leeds",))]),
            ({}, "Berlin (Hybrid, Homeoffice)", "React.", [
                ("work_setup", ("hybrid",)), ("commutable", ("Berlin (Hybrid, Homeoffice)",)),
            ]),
            ({"work_setup": ["hybrid"]}, "France (remote)", "", [("work_setup", ("remote",)), ("", ("France (remote)",))]),
            ({"work_setup": ["on-site"], "commutable": ["York"]}, "Leeds", "", [("commutable", ("Leeds",))]),
            ({"locations_ok": ["Leeds"]}, "York", "Fully remote.", [("locations_ok", ("York",))]),
            ({"locations_ok": ["Leeds", "Remote"]}, "Austin, TX (Remote)", "", [
                ("locations_ok", ("Austin, TX (Remote)",)), ("locations_blocked", ()),
            ]),
            ({"locations_ok": ["Leeds", "Remote"]}, "York (Remote)", "", [("locations_ok", ("York (Remote)",))]),
            (blocked, "Remote, Texas", "", [("locations_blocked", ("Texas",)), ("", ("Remote, Texas",))]),
        ):  # fmt: skip
            with self.subTest(loc=loc, over=over):
                self.assertEqual(self.matched(over, loc=loc, text=text), matched)

    def test_an_advert_only_for_a_place_you_blocked_names_your_entry(self) -> None:
        self.assertEqual(
            self.matched({"locations_blocked": ["Texas"]}, text="Remote. React. You must be based in Texas."),
            [("locations_blocked", ("Texas",))],
        )

    # What changing a setting that a reason names does to it. A reason with no setting leaves nothing to change.
    CHANGES: ClassVar[dict[str, Callable[[Any, tuple[str, ...]], Any]]] = {
        "job_titles": lambda now, _: [*now, "engineer*", "manager*"],
        "title_exclude": lambda now, words: [e for e in now if e not in words],
        "core_title_exclude": lambda now, words: [e for e in now if e not in words],
        "work_setup": lambda now, words: [*now, *(words or ["hybrid"])],
        "commutable": lambda now, words: [*now, *words],
        "office_days_max": lambda _, words: int(words[0]),
        "locations_ok": lambda now, words: [
            *now,
            *(re.sub(r"Remote, | \(.+", "", w) for w in words),
        ],  # the place alone
        "locations_blocked": lambda now, words: [e for e in now if e not in words] or ["Nowhere"],
        "employment_types": lambda now, words: [*now, *words],
        "advert_must_mention": lambda *_: [],
        "salary_floor": lambda *_: 0,
        "off_stack_must_haves": lambda now, words: [e for e in now if e not in words],
    }

    def test_changing_every_setting_that_is_named_lets_the_role_through(self) -> None:
        ways = [["remote"], ["on-site"], ["remote", "hybrid"]]
        own = [{}, {"locations_ok": ["Leeds", "Remote"]}, {"locations_blocked": ["Berlin"], "commutable": ["London"]}]
        places = ["", "Leeds", "Berlin", "Gaillimh", "Austin, TX"]
        kinds = ["{}", "{} (Hybrid)", "{} (On-site)", "{} (Hybrid, Homeoffice)", "Remote, {}"]
        texts = ["React. Fully remote.", "React. 4 days a week in the office. You must be based in Berlin."]
        more = {"title": "Junior Office Manager", "employment": "Contract", "pay": "£20,000"}
        for way, over in itertools.product(ways, own):
            cfg = CFG | {"work_setup": way, "office_days_max": 2, "locations_ok": [], "locations_blocked": []} | over
            rules = Rules(cfg)
            for place, kind, text in itertools.product(places, kinds, texts):
                job = listing(loc=kind.format(place), text=text) | (more if place == "Berlin" else {})
                named = broken(dict(job), rules)
                new = dict(cfg)
                for b in named:
                    if b.setting:
                        new[b.setting] = self.CHANGES[b.setting](new[b.setting], b.words)
                left = {(b.setting, b.words) for b in broken(dict(job), Rules(new))}
                with self.subTest(way=way, over=over, loc=job["loc"], text=text, named=named):
                    self.assertLessEqual(left, {(b.setting, b.words) for b in named if not b.setting})

    def test_every_golden_advert_breaks_first_the_rule_it_is_dropped_for(self) -> None:
        for case in GOLDEN:
            with self.subTest(case["job"]["co"]):
                found = broken(dict(case["job"]), Rules(CFG))
                self.assertEqual(found[0].rule if found else None, GOLDEN_GATE[case["job"]["co"]][0])

    def test_a_run_saves_the_first_beside_its_name_and_it_reads_back_the_same(self) -> None:
        log: list[dict[str, Any]] = []
        job = listing(title="Junior Frontend Engineer", pay="£40,000")
        gate([dict(job)], CFG, set(), set(), log)
        self.assertEqual(log[0]["rule"], "title")
        self.assertEqual(reasons.saved(json.loads(json.dumps(log[0]))), first_broken(job, Rules(CFG)))
        self.assertEqual({b.rule for b in broken(job, Rules(CFG))}, {"title", "pay under floor"})


class SameRoleTwice(unittest.TestCase):
    """One employer's adverts with the same title, in several countries."""

    CFG: ClassVar[dict[str, Any]] = CFG | {
        "country": "Ireland",
        "currency": "",
        "locations_ok": [],
        "locations_blocked": [],
    }

    def run_gate(self, *locs: str, **over: str) -> tuple[list[str], list[tuple[str, str]]]:
        log: list[dict[str, Any]] = []
        text = "We use React. This role is fully remote."
        jobs = [listing(loc=loc, url=f"https://example.com/{i}", text=text, **over) for i, loc in enumerate(locs)]
        passed, dropped = gate(jobs, self.CFG, set(), set(), log)
        self.assertEqual(sum(dropped.values()), len(log))  # nothing goes without a line
        return [j["loc"] for j in passed], [(d["rule"], d["loc"]) for d in log]

    def test_an_advert_a_rule_drops_does_not_hide_its_twin(self) -> None:
        passed, log = self.run_gate("Remote (US)", "Remote, Ireland")
        self.assertEqual((passed, [loc for _, loc in log]), (["Remote, Ireland"], ["Remote (US)"]))

    def test_a_second_advert_that_passes_is_logged_as_listed_twice(self) -> None:
        self.assertEqual(
            self.run_gate("Remote, Ireland", "Dublin (Remote)"),
            (["Remote, Ireland"], [("listed twice", "Dublin (Remote)")]),
        )

    def test_the_one_with_no_doubt_about_its_place_is_kept(self) -> None:
        self.assertEqual(
            self.run_gate("Remote (Tuam)", "Remote, Ireland"),
            (["Remote, Ireland"], [("listed twice", "Remote (Tuam)")]),
        )

    def test_employers_named_after_places_are_not_one_employer(self) -> None:
        jobs = [
            listing(co=co, url=f"https://example.com/{co}") for co in ("Remote Germany", "Cork Remote", "\u682a\u5f0f")
        ]
        self.assertEqual(len(gate(jobs, CFG, set(), set())[0]), 3)


class PlacesAtHome(unittest.TestCase):
    """A town or state of your own country, and a place on no list, is never dropped as if it were abroad."""

    REMOTE = "We use React. This role is fully remote within Australia."

    def why(self, country: str, loc: str, text: str = REMOTE, **over: Any) -> str | None:
        built_in = {"currency": "", "salary_floor": 0, "locations_ok": [], "locations_blocked": []}
        return drop_reason(listing(loc=loc, text=text), Rules(CFG | built_in | {"country": country} | over))

    def doubt(self, country: str, loc: str) -> str:
        cfg = CFG | {"country": country, "currency": "", "locations_ok": [], "locations_blocked": []}
        return where_doubt(listing(loc=loc, text=self.REMOTE), Rules(cfg))

    def test_a_state_or_its_code_is_in_your_country(self) -> None:
        for country, locs in {
            "Australia": ("Perth, WA", "Hobart, TAS", "Parramatta NSW 2150", "Perth WA", "Queensland", "NSW"),
            "Canada": ("Calgary, AB", "Edmonton, Alberta", "CA-AB-Calgary", "Montréal, QC"),
            "United States": ("Denver, CO", "Ohio"),
        }.items():
            for loc in locs:
                with self.subTest(loc):
                    self.assertIsNone(self.why(country, loc))
                    self.assertEqual(self.doubt(country, loc), "")

    def test_a_town_on_no_list_passes_with_a_doubt_when_the_advert_is_plainly_remote(self) -> None:
        for country, loc, text in (
            ("Australia", "Perth", self.REMOTE),
            ("Germany", "Leipzig", "React. Bis zu 100% remote m\u00f6glich."),
            ("Germany", "Leipzig", "React. Up to 100% remote possible."),
        ):
            with self.subTest(text):
                self.assertIsNone(self.why(country, loc, text))
                self.assertIn("cannot tell which country", self.doubt(country, loc))
        self.assertEqual(self.why("Germany", "Leipzig", "React. Some of us work remotely."), "location")

    def test_a_place_known_to_be_abroad_still_drops(self) -> None:
        for country, loc in (
            ("Australia", "Seattle, WA"),
            ("Australia", "Denver, CO"),
            ("United Kingdom", "Perth, WA"),
            ("Ireland", "Berlin"),
            ("Germany", "Kenya"),
        ):
            with self.subTest(loc):
                self.assertEqual(self.why(country, loc), "location")

    def test_a_word_in_capitals_is_not_a_state(self) -> None:
        for loc in ("Hybrid, ON-SITE", "REMOTE OR HYBRID", "WORK IN OFFICE"):
            with self.subTest(loc):
                self.assertFalse(Rules(CFG | {"country": "Canada", "locations_ok": []}).own_code.search(loc))
                self.assertFalse(Rules(CFG | {"country": "United States", "locations_ok": []}).own_code.search(loc))

    def test_other_words_for_remote_in_the_location(self) -> None:
        for country, loc in (
            ("India", "Work from home"),
            ("India", "WFH"),
            ("Germany", "Deutschland, 100% Homeoffice"),
            ("Canada", "Qu\u00e9bec (T\u00e9l\u00e9travail)"),
        ):
            with self.subTest(loc):
                self.assertIsNone(self.why(country, loc, "We use React."))

    def test_one_name_of_a_town_in_reach_stands_for_the_others(self) -> None:
        office = {"commutable": ["Bengaluru", "Munich"], "work_setup": ["remote", "hybrid", "on-site"]}
        for loc in ("Bangalore, Karnataka", "IN-KA-Bangalore", "M\u00fcnchen (Hybrid)"):
            with self.subTest(loc):
                self.assertIsNone(self.why("India", loc, "We use React in the office.", **office))
        hague = {"commutable": ["Den Haag"], "work_setup": ["hybrid"]}
        for loc in ("The Hague (Hybrid)", "'s-Gravenhage (Hybrid)"):
            with self.subTest(loc):
                self.assertIsNone(self.why("Netherlands", loc, "We use React in the office.", **hague))

    def test_northern_ireland_is_not_ireland(self) -> None:
        self.assertEqual(self.why("Ireland", "Remote, Northern Ireland"), "remote elsewhere")
        self.assertEqual(self.why("United Kingdom", "Remote, New South Wales"), "remote elsewhere")
        self.assertIsNone(self.why("United Kingdom", "Remote, Northern Ireland"))
        self.assertIsNone(self.why("Ireland", "Remote, UK and Ireland"))
        self.assertIsNone(self.why("Australia", "South Australia", "React. Work remotely."))

    def test_a_list_of_your_own_still_decides_alone(self) -> None:
        for loc in ("Perth, WA", "Perth", "Queensland"):
            with self.subTest(loc):
                self.assertEqual(self.why("Australia", loc, locations_ok=["Sydney", "Remote"]), "location")
        text = "React. You must be based in New Zealand. Remote."
        self.assertIsNone(self.why("Australia", "Remote", text, locations_ok=["Sydney", "Remote"]))

    def test_an_advert_that_asks_you_to_live_in_another_country_of_your_region_is_a_doubt(self) -> None:
        for country, loc, text, doubted in (
            ("Ireland", "Remote", "You must be based in Germany.", True),
            ("Ireland", "Remote", "You must live in Austria.", True),
            ("Ireland", "Remote", "Only open to candidates based in France.", True),
            ("Ireland", "Remote", "You must be based in UK&I.", True),
            ("Ireland", "Remote", "Must be based in Germany. If you live in another EU country, we hire you.", True),
            ("Canada", "Remote", "You must be located within US time zones.", True),
            ("Canada", "Remote (US or Canada)", "US candidates must live in the US.", True),
            ("Ireland", "Remote", "You must be based in the EU.", False),
            ("Ireland", "Remote", "You need the right to work in Germany.", False),
            ("Ireland", "Remote", "If you are based in Germany, read our privacy notice.", False),
            ("Ireland", "Remote", "We are based in Berlin.", False),
        ):
            with self.subTest(text):
                cfg = CFG | {"country": country, "currency": "", "locations_ok": [], "locations_blocked": []}
                job = listing(loc=loc, text=f"React. Remote. {text}")
                self.assertIsNone(drop_reason(job, Rules(cfg)))
                self.assertEqual("the advert says" in where_doubt(job, Rules(cfg)), doubted)

    def test_your_own_country_wins_over_a_states_code(self) -> None:
        for country, loc in (
            ("India", "Chennai, TN, IN"),
            ("Germany", "Halle, SA, DE"),
            ("Germany", "Halle, SA, Germany"),
        ):
            with self.subTest(loc):
                self.assertIsNone(self.why(country, loc))
        self.assertEqual(self.why("United Kingdom", "Chennai, TN, IN"), "location")

    def test_a_country_with_a_town_in_reach_raises_no_doubt(self) -> None:
        reach = {"commutable": ["Zurich"], "work_setup": ["remote", "hybrid"]}
        cfg = CFG | {"country": "Germany", "currency": "", "locations_ok": [], "locations_blocked": []} | reach
        job = listing(loc="Remote", text="React. Remote. You must be based in Switzerland.")
        self.assertEqual(where_doubt(job, Rules(cfg)), "")

    def test_us_hours_are_no_doubt_in_north_america(self) -> None:
        for country, doubted in (("Canada", False), ("Ireland", True)):
            job = listing(loc="Remote", text="React. Core hours are 10 to 3 in the EST time zone.")
            cfg = CFG | {"country": country, "currency": "", "locations_ok": [], "locations_blocked": []}
            self.assertEqual("US clock" in where_doubt(job, Rules(cfg)), doubted)


class TitlesInAnyOrder(unittest.TestCase):
    """A job title of two or three words is found in another order, with one word between."""

    def test_the_words_of_a_title_in_another_order(self) -> None:
        found = title_matcher(["iOS developer", "mobile engineer", "Android developer", "mobile developer"])
        for title in (
            "Software Developer, iOS",
            "iOS Software Developer",
            "Senior Software Engineer, Mobile",
            "Mobile App Developer",
            "Senior Developer - Android",
            "iOS Developer",
        ):
            with self.subTest(title):
                self.assertTrue(found.search(title))
        for title in ("Developer Relations Lead for iOS", "Software Developer", "Mobile Product Manager"):
            with self.subTest(title):
                self.assertFalse(found.search(title))

    def test_an_expression_of_your_own_is_read_as_written(self) -> None:
        self.assertFalse(title_matcher(["re:iOS developer"]).search("Developer, iOS"))
        self.assertTrue(title_matcher("web developer or data engineer*").search("Engineer, Data"))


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
            "This role is open to candidates based in the United States only.",
            "Remote if you are located in the USA and reside in one of these states.",
            "Please apply only if you are based in the United States.",
            "We can only hire you if you are resident in Canada.",
            "Remote (India)",
        ]:
            with self.subTest(text):
                self.assertEqual(self.drops(text), {"restricted elsewhere": 1})

    def test_a_notice_for_the_people_of_one_place_closes_the_job_to_nobody(self) -> None:
        for text in [
            "If you are based in New York, the salary range for this role is $120,000 to $150,000.",
            "If you're located in California, see our privacy notice for applicants.",
            "The pay depends on where you live: if you are based in the US, it is $150,000 to $180,000.",
            "If you're based in France, we'll put together an equivalent package.",
            "This role allows for a hybrid work schedule if you are based in Sydney.",
        ]:
            with self.subTest(text):
                self.assertEqual(self.drops(text), {})

    def test_us_working_hours_are_a_doubt_and_never_drop(self) -> None:
        sign = "the advert asks for working hours on a US clock"
        for country, loc, doubt in [
            ("United Kingdom", "Remote", sign),
            ("Canada", "Toronto (Remote)", ""),
            ("India", "India (Remote)", ""),
            ("United States", "Remote", ""),
        ]:
            with self.subTest(country=country, loc=loc):
                cfg = CFG | {"country": country, "currency": "", "salary_floor": 0}
                job = listing(loc=loc, text="We keep EST hours. Remote. React.")
                passed, dropped = gate([job], cfg, set(), set())
                self.assertEqual(dropped, {})
                self.assertEqual(passed[0]["where_doubt"], doubt)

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


class TextNamesYourCountry(unittest.TestCase):
    """An advert whose own text says people in your country may do the job is kept, whatever its location says."""

    ABROAD: ClassVar = {
        "United Kingdom": "EU; Berlin Office (Remote)",
        "Germany": "New York (Remote)",
        "India": "France (Remote)",
        "United States": "Toronto (Remote)",
        "Ireland": "London (Remote)",
    }

    def rules(self, country: str, **over: Any) -> Rules:
        built_in = {"currency": "", "salary_floor": 0, "locations_ok": [], "locations_blocked": []}
        return Rules(CFG | built_in | {"country": country} | over)

    def why(self, country: str, text: str, loc: str | None = None, **over: Any) -> str | None:
        job = listing(loc=self.ABROAD[country] if loc is None else loc, text=f"We use React.\n{text}")
        return drop_reason(job, self.rules(country, **over))

    def test_a_text_that_lets_people_in_your_country_apply_is_kept(self) -> None:
        for country, text in (
            (
                "United Kingdom",
                " - Based in a country where we employ engineers \u2014 the UK, Germany or Spain \u2014 with a visa.",
            ),
            ("United Kingdom", "You must be based in one of these countries:\n - Germany\n - United Kingdom\n - Spain"),
            ("United Kingdom", "You must be based in Germany or in the U.K."),
            ("United Kingdom", "Based in Ireland or Great Britain."),
            ("United Kingdom", "UK right to work required."),
            ("United Kingdom", "You need to be UK-based."),
            ("United Kingdom", "Must be based in Europe (UK, Germany, Spain)."),
            ("United Kingdom", "Must be based in the UK full time, with customers in France."),
            ("Germany", "Candidates must be located in France, Germany or Poland."),
            ("Germany", "- Located in Deutschland, with a work permit"),
            ("Germany", "You're based in Germany/Austria."),
            ("India", "You must be authorised to work in India."),
            ("India", "Open to applicants in Singapore, India and Japan."),
            ("United States", "You can work from Canada, the U.S. or Mexico."),
            ("United States", "Eligible to work in Canada or the USA."),
            ("Ireland", "You must live in the UK, the Republic of Ireland or France."),
        ):
            with self.subTest(country=country, text=text):
                self.assertIsNone(self.why(country, text))

    def test_a_mere_mention_of_your_country_changes_nothing(self) -> None:
        for country, text in (
            ("United Kingdom", "We are headquartered in London."),
            ("United Kingdom", "We have remote engineers based in the UK and Germany."),
            ("United Kingdom", "Based in London, Acme builds software."),
            ("United Kingdom", "Based in London, we build software."),
            ("United Kingdom", "You can work from our London office."),
            ("United Kingdom", "You will work in the UK sales team."),
            ("United Kingdom", "You must be able to work with customers in the UK."),
            ("United Kingdom", "Substantial overlap with UK working hours."),
            ("United Kingdom", "You must be able to work in the UK and European time zones."),
            ("Germany", "You must be able to work in German and visit our Berlin office."),
            ("India", "Our customers are in India."),
            ("United States", "You must be able to join us."),
        ):
            with self.subTest(country=country, text=text):
                self.assertIn(self.why(country, text), ("location", "remote elsewhere"))

    def test_a_list_that_leaves_your_country_out_changes_nothing(self) -> None:
        for country, text in (
            ("United Kingdom", "Work from anywhere in Europe except the UK."),
            ("United Kingdom", "You must be based in Europe (excluding the UK)."),
            ("United Kingdom", "You must be based in Germany, UK excluded."),
            ("United Kingdom", "You must be based outside the UK."),
            ("United Kingdom", "You must not be based in the UK."),
            ("United Kingdom", "This role is not open to candidates in the UK."),
            ("United Kingdom", "You do not have to be based in the UK."),
            ("Germany", "You must be based in the EU, not Germany."),
            ("India", "We cannot accept applicants based in Singapore or India."),
        ):
            with self.subTest(country=country, text=text):
                self.assertIsNotNone(self.why(country, text))

    def test_a_no_about_something_else_is_not_a_no_to_you(self) -> None:
        for text in (
            "We cannot sponsor visas so you must have the right to work in the UK.",
            "Do not apply unless you have the right to work in the UK.",
            "If you don't have the right to work in the UK, we cannot hire you.",
            "We cannot hire anyone without the right to work in the UK.",
            "Must be based in the UK, Germany or Spain, not France.",
        ):
            with self.subTest(text):
                self.assertIsNone(self.why("United Kingdom", text))

    def test_a_word_or_a_longer_name_that_holds_your_countrys_is_not_it(self) -> None:
        for country, text in (
            ("United Kingdom", "You must be based in New South Wales."),
            ("United Kingdom", "You must be based in New England."),
            ("Ireland", "You must be based in Northern Ireland."),
            ("India", "You must be based in Indiana or Indianapolis."),
            ("United States", "You must be able to work in Canada or us."),
        ):
            with self.subTest(country=country, text=text):
                self.assertIsNotNone(self.why(country, text))

    def test_it_passes_with_a_doubt_that_names_the_conflict(self) -> None:
        for country, loc in self.ABROAD.items():
            with self.subTest(country):
                job = listing(loc=loc, text=f"React. You must be based in {country}.")
                doubt = where_doubt(job, self.rules(country))
                self.assertIn("only the advert's text says people in yours can apply", doubt)
                self.assertNotIn("cannot tell", doubt)

    def test_a_check_of_whoever_is_hired_and_a_privacy_notice_are_not_about_this_job(self) -> None:
        limit = "You must be based in the United States. "
        for text in (
            "Acme is required to verify your right to work in the UK and will do so before you start.",
            "Everyone hired will have to verify identity and eligibility to work in the UK.",
            "We check your right to work in the UK on your first day.",
            "For candidates residing in the EEA, UK, and Switzerland, please see our recruitment privacy notice.",
            "UK-based candidates can read our data protection policy.",
        ):
            with self.subTest(text):
                self.assertEqual(self.why("United Kingdom", limit + text, "Remote"), "restricted elsewhere")
                self.assertIsNotNone(self.why("United Kingdom", text))
        for text in (
            "You must be able to prove your right to work in the UK.",
            "We verify references, so you must be based in the UK.",
            "You must be based in the UK. See our privacy notice.",
        ):
            with self.subTest(text):
                self.assertIsNone(self.why("United Kingdom", text))

    def test_a_list_is_read_however_its_lines_and_capitals_are_written(self) -> None:
        for text in (
            "MUST BE BASED IN GERMANY OR THE UK.",
            "MUST BE BASED IN GERMANY OR IN THE UK AND IRELAND.",
            "You must be based in:\n- Germany,\n- Spain,\n- UK",
            "Based in:\n\n\u2022 Germany\n\u2022 UK\n",
            f"You must be based in {', '.join(['Bosnia and Herzegovina'] * 30)}, or the UK.",
        ):
            with self.subTest(text[:50]):
                self.assertIsNone(self.why("United Kingdom", text))

    def test_no_text_can_hold_up_a_run(self) -> None:
        # Each took seconds to minutes, or can be read in two ways at every step. An advert's text is cut at 200,000
        # characters. The slowest takes about a tenth of a second, so the limit leaves room for a slow machine.
        rules = self.rules("United Kingdom")
        for before, again in (
            ("MUST BE BASED IN ", "ALPHA OR "),
            ("MUST BE BASED IN ", "ALPHA OR IN "),
            ("MUST BE BASED IN ", "THE ALPHA AND "),
            ("", "MUST BE BASED IN ALPHA OR "),
            ("", "WORK IN UK HQ,"),
            ("must be based in", "\n"),
            ("must be based in:", "\n"),
            ("must be based in:", "\n- "),
            ("must be based in Aa", " "),
            ("must be based in ", "country - A, "),
            ("Based in ", "UK, "),
            ("", "\nBased in UK, "),
            ("", "verify your right to work in the UK "),
            ("", "not "),
        ):
            with self.subTest(before + again):
                text = (before + again * (200_000 // len(again)))[: 200_000 - 6] + " x UK."
                start = time.perf_counter()
                open_to_you(text, rules)
                self.assertLess(time.perf_counter() - start, 5)

    def test_it_wins_over_a_limit_to_another_country_in_the_text(self) -> None:
        limit = "US staff must be authorized to work in the US."
        self.assertEqual(self.why("United Kingdom", limit, "Remote"), "restricted elsewhere")
        self.assertIsNone(self.why("United Kingdom", f"{limit} UK staff need the right to work in the UK.", "Remote"))

    def test_an_office_role_abroad_still_drops(self) -> None:
        text = "You must have the right to work in the UK."
        self.assertEqual(self.why("United Kingdom", text, "Berlin"), "location")
        self.assertEqual(self.why("United Kingdom", text, "Berlin (Hybrid)"), "location")
        self.assertIsNone(self.why("United Kingdom", f"This role is remote. {text}", "Berlin"))
        self.assertIsNone(self.why("United Kingdom", f"This role is remote. {text}", ""))

    def test_a_list_of_your_own_still_decides_alone(self) -> None:
        text = "You must be based in the UK or Germany."
        self.assertEqual(self.why("United Kingdom", text, locations_ok=["UK", "Remote"]), "remote elsewhere")


class WhereDoubt(unittest.TestCase):
    """A location that names no place passes, and carries any sign that the employer hires elsewhere."""

    def test_employer_address_abroad_flags_but_never_drops(self) -> None:
        job = listing(loc="Remote (Remote)", text="React. Fully remote.", based="United States")
        passed, dropped = gate([job], CFG, set(), set())
        self.assertEqual(dropped, {})
        self.assertIn("United States", passed[0]["where_doubt"])

    def test_the_doubt_calls_the_job_site_a_job_board(self) -> None:
        # The doubt reaches the role's note, so it is held to the one vocabulary (decision 0009) here.
        from .test_documentation import board_words

        doubt = where_doubt(listing(loc="Remote", based="United States"), Rules(CFG))
        self.assertIn("job board", doubt)
        self.assertEqual(board_words(doubt), [])

    def test_us_pension_flags_a_bare_remote_location(self) -> None:
        job = listing(loc="Remote", text="React. Fully remote. Benefits: 401(k) match.")
        self.assertIn("401(k)", where_doubt(job, Rules(CFG)))

    def test_no_doubt_when_the_location_names_your_country(self) -> None:
        job = listing(text="React. Fully remote. 401(k) for US staff.", based="United States")
        self.assertEqual(where_doubt(job, Rules(CFG)), "")


# Adverts by the board's field, the title, the text, or the field and the text, for someone who takes permanent work: what the rule before
# employment_types did with each, run on that code, and what it does now. True is dropped.
EMPLOYMENT_CASES: list[tuple[str, str, bool, bool]] = [
    ("employment", "Permanent", False, False),
    ("employment", "fulltime_permanent", False, False),
    ("employment", "Full-time", False, False),
    ("employment", "working_student", False, False),
    ("employment", "Contract", True, True),
    ("employment", "CONTRACTOR", True, True),
    ("employment", "Contractors", True, True),
    ("employment", "Subcontractor", True, True),
    ("employment", "Contract-to-hire", True, True),
    ("employment", "Full-time contract", True, True),
    ("employment", "TEMPORARY", True, True),
    ("employment", "Fixed-term contract", True, True),
    ("employment", "INTERN", True, True),
    ("employment", "Internship", True, True),
    ("employment", "Part time", True, True),
    ("employment", "PART_TIME", True, True),
    ("employment", "['Part-Time']", True, True),
    ("employment", "parttime_permanent", True, True),
    ("employment", "Perm", False, False),
    ("employment", "Unlimited contract", True, False),
    ("employment", "Indefinite contract", True, False),
    ("employment", "Open-ended contract", True, False),
    ("employment", "Full-time, Contract", True, False),
    ("employment", "FULL_TIME, CONTRACTOR", True, False),
    ("employment", "Full-time or Contract", True, False),
    ("employment", "Full-time / Internship", True, False),
    ("employment", "Full-time, Permanent contract", True, False),
    ("employment", "Contract or permanent", True, False),
    ("employment", "Permanent & Contract", True, False),
    ("employment", "Permanent + Contract", True, False),
    ("employment", "Permanent - Contract", True, False),
    ("employment", "Permanent, Contract", True, False),
    ("employment", "Permanent/Contract", True, False),
    ("employment", "Full-time / Part-time", True, False),
    ("employment", "full-or-part-time", True, False),
    ("employment", "Full or part time", True, False),
    ("employment", "Full/part-time", True, False),
    ("employment", "International", True, False),
    ("employment", "fulltime_fixed_term", False, True),
    ("employment", "Fixed-term", False, True),
    ("employment", "temp", False, True),
    ("employment", "freelance", False, True),
    ("title", "Frontend Engineer (Contract)", False, False),
    ("title", "Frontend Engineer, Contract Automation", False, False),
    ("title", "Frontend Engineer, Freelance Marketplace", False, False),
    ("title", "Frontend Engineer, Internship Platform", False, False),
    ("text", "A contract role.", True, True),
    ("text", "A freelance position.", True, True),
    ("text", "A fixed-term role.", True, True),
    ("text", "Outside IR35.", True, True),
    ("text", "Inside IR35.", True, True),
    ("text", "A good day rate.", True, False),
    ("text", "We pay $60/hr.", True, False),
    ("text", "We pay £50 - £60 per hour.", True, False),
    ("text", "The hourly rate is fair.", True, False),
    ("text", "A part-time role.", True, True),
    ("text", "A permanent role, or fixed-term cover.", False, False),
    ("text", "A contract role. No agencies.", True, True),
    ("text", "No agencies. A contract role.", True, True),
    ("text", "This is not a contract role.", True, False),
    ("text", "This is not a part-time, freelance, or contract position.", True, False),
    ("text", "This isn't a freelance position.", True, False),
    ("text", "We never offer a fixed-term contract.", True, False),
    ("text", "A salaried job, without a contract basis.", True, False),
    ("text", "We know IR35 well.", True, False),
    ("text", "A 12 month contract.", False, False),
    ("text", "Our interns love it.", False, False),
    ("text", "A smart contract role with Solidity.", True, False),
    ("text", "A full-time role. We support part-time study.", True, False),
    ("text", "A part-time role, or full-time.", True, False),
    ("text", "Open to full or part-time work.", True, False),
    ("text", "We support part-time study.", True, False),
    ("text", "This role is part-time.", True, False),
    ("text", "We process 10,000 events per hour.", True, False),
    ("text", "You will build fixed-term mortgages.", True, False),
    ("text", "A 12-month fixed-term contract.", True, True),
    ("text", "A full-time or part-time contract.", True, False),
    ("field and text", "Permanent // A contract role.", True, False),
    ("field and text", "Permanent // A fixed-term contract.", True, False),
    ("field and text", "Permanent // A part-time role.", True, False),
    ("field and text", "Permanent // We pay £60 per hour.", True, False),
    ("field and text", "Full-time, Contract // A contract role.", True, True),
    ("field and text", "Full-time // A contract role.", True, True),
]


class EmploymentTypes(unittest.TestCase):
    """An advert is dropped for its employment only when it surely names a kind, and none you accept."""

    TEXT = "Fully remote. React and TypeScript. "

    def dropped(self, accepted: list[str], **over: Any) -> bool:
        cfg = CFG | {"employment_types": accepted, "title_exclude": [], "core_title_exclude": []}
        why = drop_reason(listing(**({"employment": "", "text": self.TEXT} | over)), Rules(cfg))
        self.assertIn(why, (None, "employment type"))
        return why is not None

    def advert(self, where: str, said: str) -> dict[str, Any]:
        if where == "field and text":
            field, text = said.split(" // ")
            return {"employment": field, "text": self.TEXT + text}
        return {where: self.TEXT + said if where == "text" else said}

    def test_every_case_on_the_list_does_what_the_list_says(self) -> None:
        for where, said, _, now in EMPLOYMENT_CASES:
            with self.subTest(said, where=where):
                self.assertEqual(self.dropped(["permanent"], **self.advert(where, said)), now)

    def test_a_kind_you_accept_in_the_field_wins_over_the_text(self) -> None:
        for field in ("Contract", "Full-time, Contract"):
            self.assertFalse(self.dropped(["contract"], employment=field, text=self.TEXT + "A fixed-term role."))

    def test_each_kind_passes_when_you_accept_it_and_drops_when_you_do_not(self) -> None:
        kinds = {
            "permanent": ("Permanent", "fulltime_permanent", "Full-time, Permanent contract"),
            "fixed-term": ("fulltime_fixed_term", "TEMPORARY", "Fixed-term contract"),
            "contract": ("Contract", "CONTRACTOR", "freelance", "Subcontractor"),
            "internship": ("INTERN", "Internship"),
        }
        for kind, fields in kinds.items():
            for field in fields:
                with self.subTest(field):
                    self.assertFalse(self.dropped([kind], employment=field))
                    others = [k for k in kinds if k != kind and (kind, k) != ("fixed-term", "contract")]
                    self.assertTrue(self.dropped(others, employment=field))
        self.assertFalse(self.dropped(["permanent", "part-time"], employment="parttime_permanent"))

    def test_a_fixed_term_passes_when_you_take_contracts(self) -> None:
        for advert in ({"employment": "Fixed Term"}, {"text": self.TEXT + "A 12 month fixed term contract."}):
            with self.subTest(advert):
                self.assertFalse(self.dropped(["permanent", "contract"], **advert))
                self.assertTrue(self.dropped(["permanent"], **advert))

    def test_temps_plein_is_full_time_and_temps_partiel_part_time(self) -> None:
        self.assertFalse(self.dropped(["permanent"], employment="Temps plein"))
        self.assertTrue(self.dropped(["permanent"], employment="Temps partiel"))
        self.assertFalse(self.dropped(["permanent", "part-time"], employment="Temps partiel"))

    def test_a_choice_passes_when_you_accept_either(self) -> None:
        for field in (
            "Contract or permanent",
            "Permanent, Contract",
            "Permanent & Contract",
            "Permanent \u2013 Contract",
        ):
            with self.subTest(field):
                self.assertFalse(self.dropped(["permanent"], employment=field))
                self.assertFalse(self.dropped(["contract"], employment=field))
                self.assertTrue(self.dropped(["internship"], employment=field))

    def test_what_the_text_names_passes_when_you_accept_it(self) -> None:
        for said, kinds in (
            ("A fixed-term role.", ["fixed-term"]),
            ("A contract role.", ["contract"]),
            ("Outside IR35.", ["contract"]),
            ("A part-time role.", ["part-time"]),
        ):
            for kind in kinds:
                with self.subTest(said, kind=kind):
                    self.assertFalse(self.dropped(["permanent", kind], text=self.TEXT + said))

    def test_the_text_is_read_only_when_the_field_names_no_kind_of_contract(self) -> None:
        self.assertFalse(self.dropped(["permanent"], employment="Permanent", text=self.TEXT + "Fixed-term cover too."))
        self.assertFalse(self.dropped(["permanent"], employment="Full-time", text=self.TEXT + "A part-time role too."))
        self.assertTrue(self.dropped(["permanent"], employment="Full-time", text=self.TEXT + "A contract role."))

    def test_a_permanent_advert_is_dropped_for_someone_who_takes_contract_work_only(self) -> None:
        self.assertTrue(self.dropped(["contract"], text=self.TEXT + "This is a permanent position."))
        self.assertFalse(self.dropped(["contract"], text=self.TEXT + "Permanent residents may apply."))

    def test_a_rate_that_can_reach_the_floor_is_never_under_it(self) -> None:
        cfg = CFG | {"employment_types": ["contract"], "salary_floor": 50000}
        for rate in ("£500 per day", "£450-£550 a day", "£60/hr", "£9,000 per month"):
            with self.subTest(rate):
                job = listing(employment="Contract", pay=rate, text=self.TEXT)
                self.assertIsNone(drop_reason(job, Rules(cfg)))

    def test_a_rate_is_under_the_floor_only_when_a_full_year_of_it_is(self) -> None:
        cfg = CFG | {"employment_types": ["contract"], "salary_floor": 50000}
        for rate, text, why in (
            ("£180 per day", "", "pay under floor"),
            ("£20 per hour", "", "pay under floor"),
            ("£3,800 per month", "", None),  # 14 months of it would reach the floor
            ("", "Pay is £180 per day. ", None),
        ):
            with self.subTest(rate + text):
                job = listing(employment="Contract", pay=rate, text=text + self.TEXT)
                self.assertEqual(drop_reason(job, Rules(cfg)), why)
