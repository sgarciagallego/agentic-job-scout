"""Tests for liveness.py: the fields it writes into role notes."""

from __future__ import annotations

import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from rolecrawl import job_boards, liveness, vault_files, yaml_text
from rolecrawl.job_boards import BOARD, board_of, slug_of
from rolecrawl.yaml_text import set_field

from .support import CFG, only_in_cloud


class Notes(unittest.TestCase):
    def test_setting_a_property_leaves_a_wrapped_one_whole_and_replaces_all_of_its_own_old_value(self) -> None:
        mine = "motivation: >-\n  status: is what\n\n  --- I wrote"
        text = f'---\n{mine}\nstatus: "Shortlisted"\n---\nBody\n'
        self.assertEqual(yaml_text.set_field(text, "status", "To draft"), text.replace("Shortlisted", "To draft"))
        self.assertEqual(
            yaml_text.set_field(text, "motivation", "Short"),
            '---\nmotivation: "Short"\nstatus: "Shortlisted"\n---\nBody\n',
        )

    def test_a_status_that_obsidian_saved_as_a_list_of_one_is_that_status(self) -> None:
        """Dragging a card saves it so on a device where `status` counts as a list (board-and-watcher.md)."""
        for lines, status in (
            ("status:\n  - To draft", "To draft"),
            ('status: \n    - "To draft"', "To draft"),
            ("status:\n  - To draft\n  - Applied", ""),  # two: no telling which
            ("status:\n  - To draft\n  -", ""),
            ("status:\n  - To draft\n\n  - Applied", ""),  # the same with a blank line or a comment between them
            ("status:\n  - To draft\n  # or\n  - Applied", ""),
            ("status:\n  - To draft\n# or\n \n  - Applied", ""),
            ("status:\n  - To draft\n  # my own words", ""),  # set_field would take them away
            ("status:\n  - To draft\n    or not", ""),
            ("status:\n  - To draft\n- Applied", ""),
            ("status:\n  - To draft\n\n# my own words", "To draft"),  # below the list, where set_field leaves them
            ("status:\n- To draft", ""),  # not as Obsidian writes it, and set_field would leave the item behind
            ("status:\ntags:\n  - To draft", ""),
            ("status:", ""),
        ):
            for after in ("", "\nadvert:"):
                with self.subTest(lines, after=after):
                    text = f"---\ncompany: Acme\n{lines}{after}\n---\n\n- Offer\n"
                    self.assertEqual(yaml_text.frontmatter(text, "status"), status)
        self.assertEqual(yaml_text.frontmatter("---\ntags:\n  - job-role\n---\n", "tags"), "")
        note = "---\nstatus:\n  - To draft\nadvert:\n---\n"
        self.assertEqual(yaml_text.set_field(note, "status", "Drafting"), '---\nstatus: "Drafting"\nadvert:\n---\n')

    def test_set_field_quotes_text_and_writes_booleans_bare(self) -> None:
        note = '---\nstatus: "Shortlisted"\n---\n\n# Role\n'
        note = set_field(set_field(note, "status", "Applied"), "research", True)
        self.assertIn('status: "Applied"', note)
        self.assertIn("research: true", note)
        self.assertTrue(note.endswith("---\n\n# Role\n"))

    def test_set_field_writes_a_date_bare_as_obsidian_stores_one(self) -> None:
        note = "---\nstatus: Applied\napplied:\n---\n"
        self.assertEqual(set_field(note, "applied", date(2026, 12, 9)), note.replace("applied:", "applied: 2026-12-09"))

    def test_setting_a_property_never_changes_your_text_below_a_line_of_dashes(self) -> None:
        yours = "\n# Role\n\nstatus: what I asked them\n\n---\n\nMore of mine\n"
        note = set_field('---\nstatus: "Shortlisted"\n---\n' + yours, "status", "Applied")
        self.assertEqual(note, '---\nstatus: "Applied"\n---\n' + yours)

    def test_setting_a_property_to_the_value_it_has_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Index.md"
            note.write_text('---\nstatus: "Applied"\n---\n', encoding="utf-8")
            with mock.patch("rolecrawl.files.write_text") as write:
                vault_files.change_field(note, "status", "Applied")
                write.assert_not_called()
                vault_files.change_field(note, "status", "Rejected")
                write.assert_called_once()

    def test_workday_slug_from_advert_url(self) -> None:
        url = "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers/job/UK---Cambridge/Frontend_R-1"
        slugs = [slug_of(m, ats) for pattern, ats in BOARD if (m := re.search(pattern, url, re.I))]
        self.assertEqual(slugs, ["astrazeneca/wd3/Careers"])


class BoardAddresses(unittest.TestCase):
    """Which job board an advert's address is on: what liveness, direct.ats_of and a hand-added advert all read."""

    def test_smartrecruiters_teamtailor_and_breezy_addresses_name_their_board(self) -> None:
        # Shapes from public postings: SmartRecruiters' own (jobs.smartrecruiters.com/<company>/<id>-<title>),
        # Teamtailor's own careers site and its job ids, and Breezy's <company>.breezy.hr/p/<id>-<title>.
        cases = {
            "https://jobs.smartrecruiters.com/smartrecruiters/743999900097990-product-designer": (
                "smartrecruiters",
                "smartrecruiters",
            ),
            "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend-engineer?trid=x": (
                "smartrecruiters",
                "Acme",
            ),
            "https://career.teamtailor.com/jobs/8049090-strategic-partnership-manager-chicago": (
                "teamtailor",
                "career",
            ),
            "https://polestar.teamtailor.com/jobs/7610594-customer-engagement-advisor-denmark/applications/new": (
                "teamtailor",
                "polestar",
            ),
            "https://acme.teamtailor.com": ("teamtailor", "acme"),
            "https://shown-media.breezy.hr/p/aa5aa1ecfe83-content-writer": ("breezy", "shown-media"),
            "https://blenderbox.breezy.hr/p/54b80fa53f6d-ux-strategist/apply": ("breezy", "blenderbox"),
        }
        for url, (ats, slug) in cases.items():
            with self.subTest(url):
                self.assertEqual(board_of(url), {"ats": ats, "slug": slug})

    def test_the_providers_own_sites_and_lookalike_hosts_name_no_board(self) -> None:
        for url in (
            "https://www.teamtailor.com/en/pricing",
            "https://app.teamtailor.com/companies/x",
            "https://support.teamtailor.com/en/articles/6494824-job-id",
            "https://acme.na.teamtailor.com/jobs/1234567-x",  # never read as a company called "na"
            "https://acme.teamtailor.com.example.org/jobs/1",
            "https://bixal.na.teamtailor-mail.com/",
            "https://help.breezy.hr/en/articles/5376762-custom-career-portal-domain",
            "https://breezy.hr/",
            "https://acme.breezy.hr.example.org/p/1",
            "https://www.smartrecruiters.com/smartrecruiters/74944235-experienced-seo-consultant-",
            "https://careers.acme.example/jobs/1234567-frontend",
            "https://jobs.smartrecruiters.com/oneclick-ui/company/Acme/publication/0b6e3a2c-1111-4c3d-9e8f-123456789abc",
            "https://apply.workable.com/j/3F4A5B6C7D",  # Workable's short link, never read as a company called "j"
        ):
            with self.subTest(url):
                self.assertIsNone(board_of(url))

    def test_an_address_in_capitals_names_its_board_and_its_job_too(self) -> None:
        self.assertEqual(board_of("HTTPS://JOBS.ASHBYHQ.COM/Acme/1"), {"ats": "ashby", "slug": "Acme"})
        for job in ("78d7e682-abcd-4bcd-8bcd-0123456789ab", "/j/3f4a5b6c7d"):
            with self.subTest(job):
                self.assertEqual(job_boards.job_ids(f"https://jobs.example/acme/{job}".upper()), {job})

    def test_the_boards_recognised_before_are_recognised_as_before(self) -> None:
        cases = {
            "https://jobs.ashbyhq.com/bjakcareer/78d7e682": {"ats": "ashby", "slug": "bjakcareer"},
            "https://job-boards.greenhouse.io/acme/jobs/4012345": {"ats": "greenhouse", "slug": "acme"},
            "https://jobs.lever.co/acme/x": {"ats": "lever", "slug": "acme"},
            "https://jobs.eu.lever.co/acme/x": {"ats": "lever", "slug": "acme"},
            "https://acme.recruitee.com/o/x": {"ats": "recruitee", "slug": "acme"},
            "https://apply.workable.com/acme/j/3F4A5B6C7D/": {"ats": "workable", "slug": "acme"},
            "https://apply.workable.com/jj/j/3F4A5B6C7D/": {"ats": "workable", "slug": "jj"},
            "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers/job/UK/Frontend_R-1": {
                "ats": "workday",
                "slug": "astrazeneca/wd3/Careers",
            },
        }
        for url, entry in cases.items():
            with self.subTest(url):
                self.assertEqual(board_of(url), entry)


def index(folder: Path, advert: str, status: str = "Shortlisted", listing: str = "Open") -> Path:
    """A role's Index note with these properties, in its own folder under `folder`."""
    note = folder / advert.rsplit("/", 1)[-1] / "Index.md"
    note.parent.mkdir(parents=True)
    note.write_text(
        f'---\nstatus: "{status}"\nadvert: "{advert}"\nlisting: "{listing}"\n---\n\n# Role\n', encoding="utf-8"
    )
    return note


class NewBoardsInLiveness(unittest.TestCase):
    """Roles on the newly recognised boards are read and checked like any other tracked role."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = CFG | {"roles_dir": Path(tmp.name) / "Roles", "tracker_dir": Path(tmp.name)}
        self.tt = index(self.cfg["roles_dir"], "https://acme.teamtailor.com/jobs/3681317-frontend-engineer")
        self.br = index(self.cfg["roles_dir"], "https://acme.breezy.hr/p/aa5aa1ecfe83-content-writer")
        self.sr = index(self.cfg["roles_dir"], "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend")

    def test_tracked_boards_include_teamtailor_breezy_and_smartrecruiters_roles(self) -> None:
        self.assertEqual(
            sorted(liveness.tracked_boards(self.cfg), key=lambda e: e["ats"]),
            [
                {"ats": "breezy", "slug": "acme"},
                {"ats": "smartrecruiters", "slug": "Acme"},
                {"ats": "teamtailor", "slug": "acme"},
            ],
        )

    def test_a_role_missing_twice_from_a_board_that_answered_is_closed(self) -> None:
        health = {"teamtailor:acme": {"ok": True}, "smartrecruiters:Acme": {"ok": True}, "breezy:acme": {"ok": True}}
        misses: dict[str, int] = {}
        with (
            mock.patch.object(liveness, "load_state", side_effect=lambda *_: misses),
            mock.patch.object(liveness, "save_state"),
        ):
            liveness.check(self.cfg, [], health)
            checked, closed = liveness.check(self.cfg, [], health)
        self.assertEqual((checked, len(closed)), (1, 1))
        self.assertIn('listing: "Closed"', self.tt.read_text(encoding="utf-8"))
        # SmartRecruiters' reader skips titles outside job_titles, so a role missing from it proves nothing
        self.assertIn('listing: "Open"', self.sr.read_text(encoding="utf-8"))
        # This Breezy id mixes letters and digits with no long number in it, so job_ids reads none
        self.assertIn('listing: "Open"', self.br.read_text(encoding="utf-8"))

    def test_a_role_is_never_closed_by_a_board_with_an_advert_that_could_not_be_read(self) -> None:
        misses: dict[str, int] = {}
        with (
            mock.patch.object(liveness, "load_state", side_effect=lambda *_: misses),
            mock.patch.object(liveness, "save_state"),
        ):
            for _ in range(3):
                liveness.check(self.cfg, [], {"teamtailor:acme": {"count": 4, "ok": True, "left_out": 1}})
        self.assertIn('listing: "Open"', self.tt.read_text(encoding="utf-8"))

    def test_a_role_with_a_feeds_link_is_checked_on_the_employers_own_page(self) -> None:
        note = index(self.cfg["roles_dir"], "https://himalayas.app/companies/acme/jobs/dev")
        page = "- **Employer's own page:** [recruitee](<https://acme.recruitee.com/o/1234567-dev>). More."
        before = note.read_text(encoding="utf-8")
        for section in ("Before you apply", "Details"):  # as older notes hold it, and as new ones do
            note.write_text(
                f"{before}\n## Summary\n\n{page.replace('acme', 'other')}\n\n## {section}\n\n- **Pay:** x\n{page}\n",
                encoding="utf-8",
            )
            self.assertEqual(
                liveness.employer_page(note.read_text(encoding="utf-8")), "https://acme.recruitee.com/o/1234567-dev"
            )
        self.assertEqual(liveness.employer_page(before), "")  # neither section
        feed = "- **Found on:** [himalayas](https://himalayas.app/companies/acme/jobs/dev). The advert link leads on."
        self.assertEqual(liveness.found_on(f"{before}\n## Details\n\n{feed}\n"), feed.split("(")[1].split(")")[0])
        self.assertEqual(liveness.found_on(before), "")
        self.assertIn({"ats": "recruitee", "slug": "acme"}, liveness.tracked_boards(self.cfg))
        misses: dict[str, int] = {}
        with (
            mock.patch.object(liveness, "load_state", side_effect=lambda *_: misses),
            mock.patch.object(liveness, "save_state"),
        ):
            for live, state in (
                ([{"url": "https://acme.recruitee.com/o/1234567-dev"}], "Open"),
                ([], "Open"),
                ([], "Closed"),
            ):
                liveness.check(self.cfg, live, {"recruitee:acme": {"ok": True}})
                self.assertIn(f'listing: "{state}"', note.read_text(encoding="utf-8"))

    def test_a_role_at_workables_short_link_is_neither_closed_nor_opened_as_no_board_is_known_for_it(self) -> None:
        advert = "https://apply.workable.com/j/3F4A5B6C7D"
        for listing in ("Open", "Closed"):
            with self.subTest(listing):
                note = index(self.cfg["roles_dir"] / listing, advert, listing=listing)
                cfg = self.cfg | {"roles_dir": self.cfg["roles_dir"] / listing}
                self.assertEqual(liveness.tracked_boards(cfg), [])  # nothing is asked of a board called "j"
                misses: dict[str, int] = {}
                health = {"workable:j": {"ok": True}, "workable:acme": {"ok": True}}
                with (
                    mock.patch.object(liveness, "load_state", side_effect=lambda *_, m=misses: m),
                    mock.patch.object(liveness, "save_state"),
                ):
                    for _ in range(3):
                        self.assertEqual(liveness.check(cfg, [], health), (0, []))
                self.assertIn(f'listing: "{listing}"', note.read_text(encoding="utf-8"))

    def test_a_role_still_on_its_board_stays_open(self) -> None:
        live = [{"url": "https://acme.teamtailor.com/jobs/3681317-frontend-engineer"}]
        with mock.patch.object(liveness, "load_state", return_value={}), mock.patch.object(liveness, "save_state"):
            for _ in range(2):
                liveness.check(self.cfg, live, {"teamtailor:acme": {"ok": True}})
        self.assertIn('listing: "Open"', self.tt.read_text(encoding="utf-8"))


class CloudNotes(unittest.TestCase):
    """The liveness check reads each tracked note in a run, and stops rather than take one in the cloud for empty."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.roles = Path(self.tmp.name) / "Roles"
        self.cfg = CFG | {"roles_dir": self.roles}

    def note(self, name: str, text: str) -> Path:
        index = self.roles / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(text, encoding="utf-8")
        return index

    def test_a_note_the_system_will_not_download_stops_the_check_and_is_never_written(self) -> None:
        from rolecrawl import files

        cloud = self.note("Acme", '---\nstatus: "Applied"\nadvert: "https://boards.greenhouse.io/acme/jobs/1"\n---\n')
        before = cloud.read_text(encoding="utf-8")
        for read in (lambda: liveness.tracked_boards(self.cfg), lambda: liveness.check(self.cfg, [], {})):
            with self.subTest(), only_in_cloud({cloud}), self.assertRaises(files.InCloud):
                read()
        self.assertEqual(cloud.read_text(encoding="utf-8"), before)
