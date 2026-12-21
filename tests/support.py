"""What the test modules share: the golden cases, the test settings and a listing to start from.

The golden cases in tests/golden.json are real adverts with known answers. Add one whenever
the pipeline gets a role wrong: copy the listing from ~/.cache/rolecrawl/listings/<date>_listings.json
and set expect_gate ("pass" or "drop") and expect_review ("include", "exclude" or null).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from rolecrawl import files
from rolecrawl.common import config

GOLDEN = json.loads((Path(__file__).parent / "golden.json").read_text())


TEST_CONFIG = Path(__file__).parent / "config.toml"

# The fictional user's evidence file, which the golden review cases are judged against.
EVIDENCE = Path(__file__).parent / "evidence.md"


EXAMPLE = files.SHIPPED / "config.example.toml"


def _away_from_home(cfg: dict[str, Any]) -> dict[str, Any]:
    """The test settings with every path under your home folder moved into the tests' temporary folder.

    tests/config.toml names folders such as ~/Notes, as a real config does. Nothing in a test may
    read or write there, so a test that forgets to point a path somewhere of its own still can't.
    """
    home, away = str(Path.home()), str(Path(os.environ["XDG_DATA_HOME"]).parent / "home")
    out: dict[str, Any] = {}
    for k, v in cfg.items():
        if isinstance(v, Path) and str(v).startswith(home):
            out[k] = Path(away + str(v)[len(home) :])
        elif isinstance(v, str) and v.startswith(home):
            out[k] = away + v[len(home) :]
        else:
            out[k] = v
    return out


CFG = _away_from_home(config())


def listing(**overrides: object) -> dict[str, Any]:
    base = {
        "src": "ashby",
        "co": "Acme",
        "title": "Frontend Engineer",
        "loc": "United Kingdom (Remote)",
        "date": "",
        "url": "https://example.com/1",
        "pay": "",
        "employment": "FullTime",
        "text": "We use React and TypeScript. Fully remote within the UK.",
    }
    return base | overrides
