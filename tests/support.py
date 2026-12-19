"""What the test modules share: the golden cases, the test settings and a listing to start from.

The golden cases in tests/golden.json are real adverts with known answers. Add one whenever
the pipeline gets a role wrong: copy the listing from ~/.cache/agentic-job-scout/listings/<date>_listings.json
and set expect_gate ("pass" or "drop") and expect_review ("include", "exclude" or null).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentic_job_scout import files
from agentic_job_scout.common import config

GOLDEN = json.loads((Path(__file__).parent / "golden.json").read_text())


TEST_CONFIG = Path(__file__).parent / "config.toml"


EXAMPLE = files.SHIPPED / "config.example.toml"


CFG = config()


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
