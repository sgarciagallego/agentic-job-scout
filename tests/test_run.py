"""Tests for run.py: waiting for the network before a run collects."""

from __future__ import annotations

import socket
import unittest
from unittest import mock

from rolecrawl import run


def offline() -> mock._patch[mock.MagicMock]:
    """No job board answers."""
    return mock.patch.object(socket, "create_connection", side_effect=OSError("Network is unreachable"))


def interfaces(*names: str) -> mock._patch[mock.MagicMock]:
    return mock.patch.object(socket, "if_nameindex", return_value=list(enumerate(names, 1)))


class WaitingForTheNetwork(unittest.TestCase):
    def test_a_run_you_started_never_waits_and_says_how_to_fix_it(self) -> None:
        with offline(), interfaces("lo", "wlan0"), mock.patch("time.sleep") as sleep:
            why = run.network_problem(patient=False)
        sleep.assert_not_called()
        self.assertIn("boards-api.greenhouse.io", why)
        self.assertIn("Check your network connection", why)
        self.assertIn("Nothing was changed", why)

    def test_an_unattended_run_waits_and_says_what_it_is_waiting_for(self) -> None:
        with (
            offline(),
            interfaces("lo", "wlan0"),
            mock.patch.object(run, "wait_for_network", return_value=False) as wait,
            self.assertLogs("rolecrawl.run") as logs,
        ):
            why = run.network_problem(patient=True)
        wait.assert_called_once()
        self.assertIn("waiting up to 10 minutes for the network", "\n".join(logs.output))
        self.assertIn("after 10 minutes", why)
        self.assertIn("Nothing was changed", why)

    def test_an_unattended_run_goes_on_once_the_network_is_back(self) -> None:
        with offline(), interfaces("lo", "wlan0"), mock.patch.object(run, "wait_for_network", return_value=True):
            self.assertEqual(run.network_problem(patient=True), "")

    def test_a_machine_with_no_network_connection_at_all_stops_without_waiting(self) -> None:
        with offline(), interfaces("lo"), mock.patch.object(run, "wait_for_network") as wait:
            why = run.network_problem(patient=True)
        wait.assert_not_called()
        self.assertIn("no network connection", why)
        self.assertIn("boards-api.greenhouse.io", why)

    def test_a_board_that_answers_needs_no_wait(self) -> None:
        with mock.patch.object(socket, "create_connection") as connect:
            self.assertEqual(run.network_problem(patient=True), "")
        connect.assert_called_once()

    def stops_at_once(self, *options: str, terminal: bool = False) -> None:
        with (
            offline(),
            interfaces("lo", "wlan0"),
            mock.patch("time.sleep", side_effect=AssertionError("the run waited")),
            mock.patch("sys.stdin", mock.Mock(isatty=lambda: terminal)),  # no terminal: as a timer starts it
            mock.patch("sys.stderr", mock.Mock(isatty=lambda: terminal)),
            mock.patch.object(run, "unfilled_evidence", return_value=[]),
            mock.patch("rolecrawl.roles.flat_notes", return_value=[]),
            mock.patch("sys.argv", ["rolecrawl run", *options]),
            self.assertRaises(SystemExit) as stop,
        ):
            run.run()
        self.assertIn("Check your network connection", str(stop.exception.code))

    def test_a_dry_run_offline_stops_at_once_with_the_message(self) -> None:
        self.stops_at_once("--dry-run")

    def test_a_no_review_run_offline_stops_at_once_with_the_message(self) -> None:
        self.stops_at_once("--no-review")

    def test_a_run_at_a_terminal_offline_stops_at_once_with_the_message(self) -> None:
        self.stops_at_once("--no-discover", terminal=True)

    def test_an_unattended_full_run_offline_waits_for_the_network(self) -> None:
        with self.assertRaises(AssertionError) as waited:
            self.stops_at_once("--no-discover")
        self.assertIn("the run waited", str(waited.exception))


if __name__ == "__main__":
    unittest.main()
