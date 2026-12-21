"""Tests for roles.py: restoring an archived role, with its status changed only from what it was."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import draft, roles

from .support import CFG


class Restore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "Roles").mkdir()
        self.cfg = CFG | {"roles_dir": root / "Roles"}
        self.folder = root / "Archive" / "Acme"
        self.folder.mkdir(parents=True)
        (self.folder / "Index.md").write_text('---\ncompany: "Acme"\nstatus: "Not applying"\n---\n')

    def test_a_restored_role_changes_status_only_from_the_one_it_had(self) -> None:
        with mock.patch.object(draft, "set_status", wraps=draft.set_status) as set_status:
            back = roles.restore(self.cfg, "acme")
        set_status.assert_called_once_with(self.folder / "Index.md", "Shortlisted", only_from="Not applying")
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text())

    def test_a_role_that_changed_as_it_was_restored_stays_in_the_archive(self) -> None:
        with mock.patch.object(draft, "set_status", return_value=False), self.assertRaises(SystemExit):
            roles.restore(self.cfg, "acme")
        self.assertTrue(self.folder.exists())


if __name__ == "__main__":
    unittest.main()


class StubsBesideRoleFolders(unittest.TestCase):
    """A card you add sits in Roles/ beside the role folders, and no command takes it for an old one-file role note."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.roles = Path(self.tmp.name) / "Roles"
        self.roles.mkdir()
        self.cfg = CFG | {"roles_dir": self.roles, "tracker_dir": Path(self.tmp.name), "apps_dir": None}
        # Every status a stub can have, each with company and role keys, as a view of your own may give it.
        self.stubs = []
        for n, status in enumerate(roles.STUB_STATUSES):
            p = self.roles / f"Untitled {n}.md"
            p.write_text(f"---\nstatus: {status}\ncompany:\nrole:\nadvert: https://jobs.example.com/a/{n}\n---\nText\n")
            self.stubs.append(p)
        index = self.roles / "Acme, Engineer" / "Index.md"
        index.parent.mkdir()
        index.write_text('---\ncompany: "Acme"\nrole: "Engineer"\nstatus: "Shortlisted"\nadvert: "https://a/1"\n---\n')

    def test_a_note_at_any_stub_status_is_a_stub_and_never_a_role_note(self) -> None:
        for p in self.stubs:
            self.assertTrue(roles.is_stub(p.read_text()), p.name)
            self.assertFalse(roles.is_role_note(p.read_text()), p.name)
        self.assertTrue(roles.is_role_note('---\ncompany: "Old"\nrole: "Engineer"\nstatus: "Applied"\n---\n'))

    def test_stubs_lists_the_stubs_and_nothing_else(self) -> None:
        (self.roles / "README.md").write_text("Notes about my search.\n")
        (self.roles / "Bad.md").write_bytes(b"---\nstatus: \xff\n---\n")
        self.assertEqual(roles.stubs(self.cfg), sorted(self.stubs))

    def test_flat_notes_and_the_run_s_stop_for_them_ignore_stubs(self) -> None:
        from rolecrawl import run

        self.assertEqual(roles.flat_notes(self.cfg), [])
        run.stop_for_flat_notes(self.cfg)  # no stop
        old = self.roles / "Old, Engineer.md"
        old.write_text('---\ncompany: "Old"\nrole: "Engineer"\n---\n')
        self.assertEqual(roles.flat_notes(self.cfg), [old])
        with self.assertRaises(SystemExit):
            run.stop_for_flat_notes(self.cfg)

    def test_migrate_moves_no_stub(self) -> None:
        from rolecrawl import migrate

        self.assertEqual(migrate.plan(self.cfg), [])

    def test_init_offers_no_move_for_stubs(self) -> None:
        from rolecrawl import init

        with mock.patch("rolecrawl.ui.heading") as heading, mock.patch.object(init, "yes") as yes:
            init.move_flat_notes(self.cfg, False)
        heading.assert_not_called()
        yes.assert_not_called()

    def test_conversion_of_older_role_folders_ignores_stubs(self) -> None:
        from rolecrawl import restructure

        self.assertEqual(restructure.pending(self.cfg), [])

    def test_the_commands_that_walk_role_notes_never_read_or_write_a_stub(self) -> None:
        from rolecrawl import calibrate, changes, common, liveness, publish

        before = [p.read_text() for p in self.stubs]
        self.assertEqual(roles.index_notes(self.cfg), [self.roles / "Acme, Engineer" / "Index.md"])
        self.assertEqual(
            publish.known_roles(self.cfg), {"https://a/1", common.key({"co": "Acme", "title": "Engineer"})}
        )
        self.assertIsNone(publish.tracked_as(self.cfg, {"url": "https://jobs.example.com/a/0", "co": "", "title": "x"}))
        liveness.check(self.cfg, [], {})
        changes.mark_tracked(self.cfg, [], {})
        with_stubs = calibrate.report(self.cfg)
        for p in self.stubs:
            p.unlink()
        self.assertEqual(calibrate.report(self.cfg), with_stubs)
        self.assertEqual(
            before,
            [
                f"---\nstatus: {s}\ncompany:\nrole:\nadvert: https://jobs.example.com/a/{n}\n---\nText\n"
                for n, s in enumerate(roles.STUB_STATUSES)
            ],
        )

    def test_a_stub_s_title_names_the_company_unless_obsidian_named_it(self) -> None:
        self.assertEqual(roles.stub_company(Path("Roles/Acme Ltd.md")), "Acme Ltd")
        for name in ("Untitled", "Untitled 1", "Untitled 12"):
            self.assertEqual(roles.stub_company(Path(f"Roles/{name}.md")), "")
        self.assertEqual(roles.stub_company(Path("Roles/Untitled Studio.md")), "Untitled Studio")

    def test_a_stub_s_body_is_everything_after_its_properties(self) -> None:
        self.assertEqual(
            roles.stub_body("---\nstatus: To add\nadvert:\n---\n\nSenior engineer\n\n---\nMore\n"),
            "Senior engineer\n\n---\nMore",
        )
        self.assertEqual(roles.stub_body("---\nstatus: To add\nadvert:\n---\n"), "")
        self.assertEqual(roles.stub_body("---\nstatus: To add\n"), "")
