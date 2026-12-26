"""Tests for direct.py: the employer's own advert in place of a job board's, and what is known of companies that have none."""

from __future__ import annotations

import unittest
from typing import Any

from .support import forget_sites, listing, one_day


class DirectPostings(unittest.TestCase):
    def test_unread_platform_needs_a_200_for_the_full_name(self) -> None:
        from unittest import mock

        from rolecrawl import direct

        def fake(url: str, timeout: float = 15) -> int:  # noqa: ARG001 - the same signature as direct.status
            return 200 if url == "https://join.com/companies/save-my-exams" else 404

        with mock.patch.object(direct, "status", side_effect=fake) as st:
            self.assertEqual(direct.unread_platform("Save My Exams"), "Join: https://join.com/companies/save-my-exams")
        self.assertFalse(any(c.args[0].endswith("/save") for c in st.call_args_list))  # no first-word guess

    def test_board_only_history_counts_days_and_coverage_adds_up(self) -> None:
        from unittest import mock

        from rolecrawl import direct
        from rolecrawl.publish import coverage_lines

        self.enterContext(one_day(direct))
        store: dict[str, Any] = {}
        jobs = [
            listing(src="himalayas", co="Acme", board_only=True),
            listing(src="himalayas", co="Beta", via="himalayas", direct=True),
            listing(src="ashby", co="Gamma"),
        ]
        with (
            mock.patch.object(direct, "load_state", side_effect=store.get),
            mock.patch.object(direct, "save_state", side_effect=store.__setitem__),
            mock.patch.object(direct, "unread_platform", return_value="Join: https://join.com/companies/acme"),
        ):
            direct.remember_board_only([jobs[0]])
            direct.remember_board_only([jobs[0]])  # the same day twice counts once
        h = store["board_only.json"]["acme"]
        self.assertEqual(len(h["days"]), 1)
        self.assertEqual(jobs[0]["platform"], "Join: https://join.com/companies/acme")
        cov = direct.coverage(jobs)
        self.assertEqual(cov, {"employer": 1, "board_and_direct": 1, "board_only": 1})
        text = "\n".join(coverage_lines({"coverage": cov, "board_only_history": store["board_only.json"]}))
        self.assertIn("2 (66%) were on", text)
        self.assertIn("and 1 was only on job boards", text)
        self.assertIn("**Acme**, 1 day;", text)
        self.assertIn("Join 1", text)
        self.assertEqual(coverage_lines({"coverage": None}), [])  # a rerun from saved adverts measures nothing

    def test_board_only_history_keeps_30_days_and_rechecks_unknown_platforms(self) -> None:
        from datetime import date, timedelta
        from unittest import mock

        from rolecrawl import direct

        old = (date.today() - timedelta(days=40)).isoformat()
        week = (date.today() - timedelta(days=8)).isoformat()
        store: dict[str, dict[str, Any]] = {
            "board_only.json": {"acme": {"name": "Acme", "days": [old, week], "platform": None, "probed": week}}
        }
        with (
            mock.patch.object(direct, "load_state", side_effect=store.get),
            mock.patch.object(direct, "save_state", side_effect=store.__setitem__),
            mock.patch.object(direct, "unread_platform", return_value="Join: x") as probe,
        ):
            direct.remember_board_only([listing(src="himalayas", co="Acme", board_only=True)])
        h = store["board_only.json"]["acme"]
        self.assertNotIn(old, h["days"])
        self.assertEqual(len(h["days"]), 2)
        probe.assert_called_once()
        self.assertEqual(h["platform"], "Join: x")

    def test_a_company_is_written_down_as_missing_only_when_every_site_was_asked(self) -> None:
        from unittest import mock

        from rolecrawl import direct, pace, sources

        store: dict[str, Any] = {}

        def board(entry: dict[str, str]) -> Any:
            if resting and entry["ats"] == "lever" and "acme" in entry["slug"]:
                pace.note_refused_by("api.lever.co")
            raise sources.SourceDownError("https://api.lever.co/x")

        def status(url: str) -> int | None:
            if resting and "acme" in url:
                pace.note_refused_by("join.com")
            return None

        for resting, written in ((True, {"bolt"}), (False, {"acme", "bolt"})):
            jobs = [listing(src="himalayas", co="Acme"), listing(src="himalayas", co="Bolt")]
            with (
                self.subTest(resting=resting),
                mock.patch.object(direct, "load_state", side_effect=store.get),
                mock.patch.object(direct, "save_state", side_effect=store.__setitem__),
                mock.patch.object(direct, "board", board),
                mock.patch.object(direct, "status", status),
            ):
                self.assertEqual(direct.resolve(jobs, workers=1), jobs)
                self.assertEqual(set(store["direct_misses.json"]), written)
                self.assertEqual({co for co, h in store["board_only.json"].items() if h.get("probed")}, written)

    def test_run_note_text_from_boards_cannot_add_links(self) -> None:
        from rolecrawl.publish import md_text, md_url

        self.assertNotIn("](", md_text("x](https://evil.example) [y"))
        self.assertEqual(md_url("https://a.b/c d"), "<https://a.b/c%20d>")

    def test_hibob_board_reads_the_job_ad_feed(self) -> None:
        from unittest import mock

        from rolecrawl import ats, web

        feed = {
            "jobAdDetails": [
                {
                    "id": "e404548d-07b8-4d81-80d3-52f5f6686ba2",
                    "title": "Senior Software Engineer",
                    "site": "Remote (UK)",
                    "workspaceType": "Remote",
                    "country": "United Kingdom",
                    "publishedAt": "2026-12-10T15:52:47Z",
                    "employmentType": "Permanent",
                    "description": "<p>React and Next.js</p>",
                }
            ]
        }
        with mock.patch.object(web, "get_json", return_value=feed) as get:
            (j,) = ats.board({"ats": "hibob", "slug": "acme"})
        self.assertEqual(get.call_args.kwargs["headers"], {"companyIdentifier": "acme"})
        self.assertEqual(j["url"], "https://acme.careers.hibob.com/jobs/e404548d-07b8-4d81-80d3-52f5f6686ba2")
        self.assertEqual((j["employment"], j["date"]), ("Permanent", "2026-12-10"))
        self.assertIn("Remote (UK)", j["loc"])

    def test_board_link_to_an_ats_counts_as_direct(self) -> None:
        from rolecrawl import direct

        self.assertEqual(
            direct.ats_of("https://jobs.ashbyhq.com/bjakcareer/78d7e682"), {"ats": "ashby", "slug": "bjakcareer"}
        )
        self.assertIsNone(direct.ats_of("https://himalayas.app/companies/micro1/jobs/x"))

    def test_slug_guesses_and_role_match(self) -> None:
        from rolecrawl import direct

        self.assertEqual(direct.slug_guesses("Save My Exams Ltd"), ["savemyexams", "save-my-exams", "save"])
        a = listing(co="Acme", title="Senior Frontend Engineer (Remote, UK)")
        self.assertTrue(direct.same_role(a, listing(co="acme", title="Senior Frontend Engineer")))
        self.assertFalse(direct.same_role(a, listing(co="acme", title="Backend Engineer")))

    def test_a_careers_page_jobposting_becomes_a_listing(self) -> None:
        from unittest import mock

        from rolecrawl import careers_pages, web

        page = """<html><script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
            {"@type": "JobPosting", "title": "Frontend Engineer", "datePosted": "2026-12-10",
             "hiringOrganization": {"@type": "Organization", "name": "Acme", "sameAs": "https://acme.test/", "url": null},
             "jobLocationType": "TELECOMMUTE", "applicantLocationRequirements": [{"@type": "Country", "name": "United Kingdom"}],
             "employmentType": "FULL_TIME", "url": "https://acme.test/jobs/1",
             "baseSalary": {"@type": "MonetaryAmount", "currency": "GBP", "value": {"minValue": 65000, "maxValue": 80000}},
             "description": "<p>React and TypeScript.</p>"}]}</script></html>"""
        with mock.patch.object(web, "get", return_value=page):
            jobs = careers_pages.careers_page("https://acme.test/careers")
        self.assertEqual(len(jobs), 1)
        j = jobs[0]
        self.assertEqual(
            (j["co"], j["title"], j["url"], j["date"]),
            ("Acme", "Frontend Engineer", "https://acme.test/jobs/1", "2026-12-10"),
        )
        self.assertEqual(j["loc"], "Remote (United Kingdom)")
        self.assertEqual(j["links"], ["https://acme.test"])
        self.assertEqual(j["pay"], "65000-80000 GBP")
        self.assertIn("React and TypeScript.", j["text"])

    def test_careers_page_follows_job_links(self) -> None:
        from unittest import mock

        from rolecrawl import careers_pages, web

        listing_page = (
            '<a href="/jobs/frontend-engineer">Frontend Engineer</a><a href="https://other.test/jobs/x">x</a>'
        )
        job_page = '<script type="application/ld+json">{"@type": "JobPosting", "title": "Frontend Engineer"}</script>'
        pages = {"https://acme.test/careers": listing_page, "https://acme.test/jobs/frontend-engineer": job_page}
        with (
            mock.patch.object(web, "get", side_effect=pages.get),
            mock.patch.object(web, "allowed", return_value=True),
            mock.patch.object(web, "fetch", side_effect=lambda u: web.Fetched(pages.get(u))),
        ):
            jobs = careers_pages.careers_page("https://acme.test/careers", "Acme")
        self.assertEqual([(j["co"], j["url"]) for j in jobs], [("Acme", "https://acme.test/jobs/frontend-engineer")])

    def test_a_job_link_that_leads_to_a_closed_site_keeps_the_others_and_reports_the_page_down(self) -> None:
        from unittest import mock

        from rolecrawl import careers_pages, sources, web

        page = "".join(f'<a href="/jobs/{n}">{n}</a>' for n in ("engineer-1", "engineer-2", "apply-3"))
        job_page = '<script type="application/ld+json">{"@type": "JobPosting", "title": "Frontend Engineer"}</script>'
        found = {
            "https://acme.test/jobs/engineer-1": web.Fetched(job_page),
            "https://acme.test/jobs/engineer-2": web.Fetched(None, web.Refusal.ROBOTS),
        }
        with (
            mock.patch.object(web, "get", return_value=page),
            mock.patch.object(web, "allowed", side_effect=lambda u: "apply" not in u),
            mock.patch.object(web, "fetch", side_effect=found.__getitem__),
        ):
            for refused in (web.Refusal.ROBOTS, *web.FOR_NOW):
                found["https://acme.test/jobs/engineer-2"] = web.Fetched(None, refused)
                with self.subTest(refused), self.assertRaises(sources.SourceDownError) as down:
                    careers_pages.careers_page("https://acme.test/careers", "Acme")
                self.assertEqual([j["url"] for j in down.exception.jobs], ["https://acme.test/jobs/engineer-1"])
            found["https://acme.test/jobs/engineer-2"] = web.Fetched(None, web.Refusal.GONE)
            self.assertEqual(len(careers_pages.careers_page("https://acme.test/careers", "Acme")), 1)  # one dead link


class StatusChecks(unittest.TestCase):
    """direct.status asks as politely as web.get: robots.txt, the site's gap, and a 429 waited out once."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)

    @staticmethod
    def answer(status: int) -> Any:
        from unittest import mock

        resp = mock.MagicMock()
        resp.__enter__.return_value = resp
        resp.status = status
        return resp

    @staticmethod
    def busy(wait: str) -> Exception:
        import urllib.error

        return urllib.error.HTTPError("https://busy.example/x", 429, "Too Many Requests", {"Retry-After": wait}, None)  # type: ignore[arg-type]

    def test_checks_on_one_site_are_spaced_by_its_crawl_delay(self) -> None:
        from unittest import mock

        from rolecrawl import connections, direct, web

        web._robots["https://slow.example"] = (None, 1.0)
        with (
            mock.patch.object(connections.NO_REDIRECT_OPENER, "open", return_value=self.answer(200)),
            mock.patch("time.sleep") as slept,
        ):
            direct.status("https://slow.example/a")
            direct.status("https://slow.example/b")
        self.assertGreaterEqual(slept.call_args.args[0], 0.9)

    def test_too_many_requests_waits_as_asked_once_then_the_site_is_left_alone(self) -> None:
        from unittest import mock

        from rolecrawl import connections, direct, web

        web._robots["https://busy.example"] = (None, 0.0)
        now = [1000.0]
        answers = [self.busy("2"), self.answer(200), self.busy("2")]
        with (
            mock.patch.object(connections.NO_REDIRECT_OPENER, "open", side_effect=answers) as asked,
            mock.patch("time.sleep", side_effect=lambda s: now.__setitem__(0, now[0] + s)),
            mock.patch("time.monotonic", side_effect=lambda: now[0]),
            self.assertLogs("rolecrawl.pace", "WARNING"),
        ):
            self.assertEqual(direct.status("https://busy.example/x"), 200)
            self.assertGreaterEqual(now[0], 1002)
            self.assertEqual(direct.status("https://busy.example/x"), 429)  # a second refusal
            self.assertIsNone(direct.status("https://busy.example/x"))  # not asked again
        self.assertEqual(asked.call_count, 3)


class NewBoardsInResolve(unittest.TestCase):
    """A job feed's link to a SmartRecruiters, Teamtailor or Breezy posting now counts as the employer's own."""

    def test_a_feed_link_to_a_newly_recognised_board_is_direct_and_its_board_is_added(self) -> None:
        from unittest import mock

        from rolecrawl import direct

        jobs = [
            listing(src="himalayas", co="Acme", url="https://acme.teamtailor.com/jobs/3681317-frontend-engineer"),
            listing(src="remotive", co="Bolt", url="https://bolt.breezy.hr/p/aa5aa1ecfe83-frontend-engineer"),
            listing(src="jobicy", co="Core", url="https://jobs.smartrecruiters.com/Core/743999900097990-frontend"),
            listing(
                src="ashby", co="Own", url="https://acme.teamtailor.com/jobs/1"
            ),  # already the employer's: untouched
        ]
        with (
            mock.patch.object(direct, "load_state", return_value={}),
            mock.patch.object(direct, "save_state"),
            mock.patch.object(direct, "add_companies", return_value=[]) as added,
            mock.patch.object(direct, "remember_board_only"),
            mock.patch.object(direct, "find_direct") as probe,
        ):
            only = direct.resolve(jobs)
        self.assertEqual(only, [])
        probe.assert_not_called()  # nothing left to guess a board for
        for j in jobs[:3]:
            self.assertTrue(j["direct"])
            self.assertEqual(j["via_url"], j["url"])  # the posting's address is kept
        self.assertNotIn("direct", jobs[3])
        self.assertEqual(
            added.call_args.args[0],
            [
                {"ats": "teamtailor", "slug": "acme"},
                {"ats": "breezy", "slug": "bolt"},
                {"ats": "smartrecruiters", "slug": "Core"},
            ],
        )


HIMALAYAS = "https://himalayas.app/companies/acme/jobs/frontend-engineer?utm_source=api"
ASHBY = "https://jobs.ashbyhq.com/acme/0b6e3a2c-1111-4c3d-9e8f-123456789abc"


class AFeedThatKeepsItsLink(unittest.TestCase):
    """Himalayas' terms ask that its link is the one to apply with, so only the employer's text is used."""

    def resolved(self, src: str, feeds: Any = None, employers: Any = None) -> tuple[dict[str, Any], Any]:
        from unittest import mock

        from rolecrawl import direct

        feed = listing(src=src, url=HIMALAYAS, text="The feed's short copy.", pay="") | (feeds or {})
        match = listing(src="ashby", co="acme", url=ASHBY, text="The employer's whole advert.", pay="£70,000")
        match |= employers or {}
        with (
            mock.patch.object(direct, "load_state", return_value={}),
            mock.patch.object(direct, "save_state"),
            mock.patch.object(direct, "add_companies", return_value=[]) as added,
            mock.patch.object(direct, "remember_board_only"),
            mock.patch.object(direct, "find_direct", return_value=(match, {"ats": "ashby", "slug": "acme"})),
        ):
            self.assertEqual(direct.resolve([feed]), [])
        return feed, added

    def test_the_himalayas_link_stays_and_the_employers_text_is_used(self) -> None:
        j, added = self.resolved("himalayas")
        self.assertEqual((j["url"], j["src"], j["employer_page"]), (HIMALAYAS, "himalayas", ASHBY))
        self.assertEqual((j["text"], j["pay"]), ("The employer's whole advert.", "£70,000"))
        added.assert_called_once_with([{"ats": "ashby", "slug": "acme"}])  # its later roles still come direct

    def test_another_feeds_link_gives_way_to_the_employers(self) -> None:
        j, _ = self.resolved("remotive")
        self.assertEqual((j["url"], j["via_url"], j["src"]), (ASHBY, HIMALAYAS, "ashby"))
        self.assertNotIn("employer_page", j)

    def test_the_text_comes_with_its_own_headings_and_the_links_of_both_adverts_are_kept(self) -> None:
        feed = {"shape": "#", "links": ["https://acme.example"]}
        match = {"shape": " ", "links": ["https://blog.acme.example", "https://acme.example"]}
        j, _ = self.resolved("remotive", feed, match)
        self.assertEqual((j["shape"], j["links"]), (" ", ["https://acme.example", "https://blog.acme.example"]))
        j, _ = self.resolved("remotive", feed, {"text": ""})  # the feed's text stays, and so do its headings
        self.assertEqual((j["text"], j["shape"]), ("The feed's short copy.", "#"))

    def test_the_day_that_the_employer_says_the_advert_closes_comes_with_its_text(self) -> None:
        self.assertEqual(self.resolved("remotive", None, {"closes": "2026-12-31"})[0]["closes"], "2026-12-31")
        self.assertNotIn("closes", self.resolved("remotive")[0])

    def test_the_employers_same_copy_the_next_day_is_no_edit_and_a_change_of_theirs_is(self) -> None:
        from pathlib import Path
        from unittest import mock

        from rolecrawl import changes, roles

        whole = {"src": "ashby", "co": "acme", "url": ASHBY, "text": "The employer's whole advert.", "pay": ""}
        for said in ({"pay": "£60,000"}, {"title": "Frontend Engineer (m/f/d)"}, {"loc": "Remote"}):
            with self.subTest(said):
                j, _ = self.resolved("remotive", said, {"pay": "", "loc": "" if "loc" in said else "London"})
                self.assertEqual({k: j[k] for k in said}, said)  # what the AI read
                prints: dict[str, dict[str, str]] = {}
                changes.remember([j | {"verdict": {"decision": "include"}}], prints)
                tomorrow = listing(**whole | {"loc": "" if "loc" in said else "London"})
                later = tomorrow | {"pay": "£70,000"}
                self.assertEqual(changes.flag_edited([tomorrow], {ASHBY}, prints), [])
                self.assertEqual(changes.flag_edited([later], {ASHBY}, prints), [later])
                with (
                    mock.patch.object(
                        roles, "read_notes", return_value=[(Path("Acme"), f"---\nadvert: {ASHBY}\n---\n")]
                    ),
                    mock.patch.object(roles, "name_of", return_value="Acme"),
                    mock.patch.object(changes, "change_field"),
                ):
                    told = [changes.mark_tracked({}, [copy], prints) for copy in (j, tomorrow, later)]
                self.assertEqual(told, [[], [], ["Acme"]])

    def test_the_copy_at_the_link_that_stays_is_the_one_known_as_the_version_before_read_it(self) -> None:
        both = {"fingerprint_before": "feed"}, {"fingerprint_before": "employer"}
        for src, before in (("remotive", "employer"), ("himalayas", "feed")):
            self.assertEqual(self.resolved(src, *both)[0]["fingerprint_before"], before)

    def test_a_posting_without_a_link_never_stands_in_for_the_feeds(self) -> None:
        from unittest import mock

        from rolecrawl import direct

        feed, match = listing(src="remotive", url=HIMALAYAS), listing(src="ashby", url=ASHBY)
        for there, found in (([match | {"url": ""}], None), ([match | {"url": ""}, match], match)):
            with mock.patch.object(direct, "board", return_value=there):
                self.assertEqual(direct.find_direct(feed)[0], found)

    def test_an_advert_of_a_feed_that_moves_to_the_employers_link_is_paid_for_once(self) -> None:
        from rolecrawl import changes

        def feed(text: str) -> dict[str, Any]:
            return listing(src="remotive", url=HIMALAYAS, text=text, pay="")

        prints: dict[str, dict[str, str]] = {}
        changes.remember([feed("Old words.") | {"verdict": {"decision": "exclude"}}], prints)
        # The feed's words change, and by now the employer's job board is known
        self.assertEqual(len(changes.flag_edited([feed("The feed's short copy.")], {HIMALAYAS}, prints)), 1)
        j, _ = self.resolved("remotive")
        changes.remember([j | {"verdict": {"decision": "exclude"}}], prints)
        seen = {HIMALAYAS, ASHBY}
        self.assertEqual(changes.flag_edited([feed("The feed's short copy.")], seen, prints), [])
        self.assertEqual(len(changes.flag_edited([feed("New words.")], seen, prints)), 1)

    def test_the_feeds_same_copy_the_next_day_is_no_edit(self) -> None:
        from rolecrawl import changes

        j, _ = self.resolved("himalayas")
        prints: dict[str, dict[str, str]] = {}
        changes.remember([j | {"verdict": {"decision": "include"}}], prints)
        tomorrow = listing(src="himalayas", url=HIMALAYAS, text="The feed's short copy.", pay="")
        self.assertEqual(changes.flag_edited([tomorrow], {HIMALAYAS}, prints), [])
        tomorrow["text"] = "The feed's new copy."
        self.assertEqual(changes.flag_edited([tomorrow], {HIMALAYAS}, prints), [tomorrow])

    def test_a_run_remembers_the_employers_page_too(self) -> None:
        from unittest import mock

        from rolecrawl import run

        j, _ = self.resolved("himalayas")
        j["verdict"] = {"decision": "include"}
        with mock.patch.object(run, "update_state") as update:
            run.remember_reviewed([j], {})
        self.assertLessEqual({HIMALAYAS, ASHBY}, set(update.call_args.args[1]([])))
