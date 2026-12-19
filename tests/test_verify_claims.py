"""Tests for verify_claims.py: the claim check on CVs and letters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class Claims(unittest.TestCase):
    def test_a_figure_with_a_plus_sign_is_still_checked(self) -> None:
        from agentic_job_scout import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text("<p>+44 7700 900123</p><p>Raised conversion +350% with a GraphQL rewrite.</p>")
            fails, _ = verify_claims.check_file(cv, "Built React sites.", "", [])
        self.assertTrue(any("number 350" in f for f in fails), fails)
        self.assertTrue(any("GraphQL" in f for f in fails), fails)
        self.assertFalse(any("7700" in f or "900123" in f for f in fails), fails)  # a phone line is skipped
