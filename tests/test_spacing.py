"""How far apart letters may stand, tried for this draft alone."""

from __future__ import annotations

from tests import test_read_back


class Spacing(test_read_back.PrintedForReal):
    def test_values(self) -> None:
        for v in ("0.03", "0.05", "0.06", "0.07", "0.08", "0.09"):
            print("SPACING", v, self.faults(f"h2 {{ letter-spacing: {v}em; }}", theme="classic", look_set=("theme",)))
