"""What the test modules share: the golden cases, the test settings and a listing to start from.

The golden cases in tests/golden.json are real adverts with known answers. Add one whenever
the pipeline gets a role wrong: copy the listing from ~/.cache/rolecrawl/listings/<date>_listings.json
and set expect_gate ("pass" or "drop") and expect_review ("include", "exclude" or null).
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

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


class Trace:
    """What a command did, in order: each call to a stand-in, each line it printed and each line it logged.

    Tests that pin a command's behaviour compare `events` with the list the code gave before a refactor,
    so a step that moves, goes missing or prints differently shows as one changed line.
    """

    def __init__(self) -> None:
        self.events: list[str] = []

    def fake(self, name: str, result: Any = None, effect: Callable[..., Any] | None = None) -> mock.Mock:
        """A stand-in that records its call by `name`, then returns `result` or what `effect` returns."""

        def called(*args: Any, **kwargs: Any) -> Any:
            self.events.append(f"call {name}")
            return effect(*args, **kwargs) if effect else result

        return mock.Mock(side_effect=called)

    @contextlib.contextmanager
    def watching(self, logger: str) -> Iterator[None]:
        """Record what is printed to stdout and logged to `logger` (INFO and up) while inside."""
        trace = self

        class Lines(io.StringIO):
            partial = ""

            def write(self, text: str) -> int:
                self.partial += text
                *lines, self.partial = self.partial.split("\n")
                trace.events.extend(f"print {line}" for line in lines)
                return len(text)

        class Logged(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                trace.events.append(f"{record.levelname.lower()} {record.getMessage()}")

        log, handler = logging.getLogger(logger), Logged()
        level = log.level
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        try:
            with (
                mock.patch.object(log, "propagate", False),
                mock.patch.dict(os.environ, {"COLUMNS": "88", "NO_COLOR": "1"}),
                contextlib.redirect_stdout(Lines()),
            ):
                yield
        finally:
            log.removeHandler(handler)
            log.setLevel(level)
