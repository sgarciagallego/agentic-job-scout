"""How log lines are written: in full in a log file, and short and marked for a person at a terminal."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import IO, Any, ClassVar

from . import files, ui


class LogFormatter(logging.Formatter):
    """Says in a line that the disk is full. A traceback would hide the one thing to do, and is no sign of a bug."""

    def formatException(self, ei: Any) -> str:  # noqa: N802 - the name logging calls it by
        return "The disk is full." if files.disk_full(ei[1]) else super().formatException(ei)


class TerminalFormatter(LogFormatter):
    """Log lines for a person at a terminal: no time or level label, as clig.dev asks ("Don't treat
    stderr like a log file"), and warnings and errors marked as ui.py marks them, ! and ✗."""

    MARKS: ClassVar[dict[int, tuple[str, str, str]]] = {
        logging.WARNING: ("!", "!", ui.YELLOW),
        logging.ERROR: ("✗", "x", ui.RED),
        logging.CRITICAL: ("✗", "x", ui.RED),
    }

    def format(self, record: logging.LogRecord) -> str:
        text = record.getMessage()
        if mark := self.MARKS.get(record.levelno):
            fancy, plain, colour = mark
            symbol = ui.paint(ui.symbol(fancy, plain, sys.stderr), colour, ui.BOLD, stream=sys.stderr)
            text = f"{symbol} {text}"
        if record.exc_info:
            text += "\n" + self.formatException(record.exc_info)
        return text


# Each line in full, with the date, level and module: in a log file, and on stderr off a terminal.
LOG_FORMAT = LogFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


class LogFile(logging.FileHandler):
    """A log that says nothing of a full disk: Python's own would print a traceback for each line, over the message."""

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - the name logging calls it by
        if not files.disk_full(sys.exc_info()[1]):
            super().handleError(record)


def setup_logging(log: Path | None = None) -> None:
    """Log to stderr, and append to `log` when given: `run` keeps LOGS/pipeline.log and `watch` LOGS/watch.log.

    On stderr in a terminal, short and in colour, with no time or level label; elsewhere in full
    (LOG_FORMAT), as is the file. Under --quiet, stderr shows only warnings and errors, while the file
    keeps every line. The file is left out when stderr already goes to it, as under the systemd unit,
    the cron line and a run the watcher starts, so no line is written twice.
    """
    if logging.root.handlers:  # set up already, when basicConfig would do nothing: open no file for it
        return
    handler = logging.StreamHandler()
    handler.setFormatter(TerminalFormatter() if ui.styled(sys.stderr) else LOG_FORMAT)
    to_log = log is not None and same_file(sys.stderr, log)  # stderr is the log file: keep every line in it
    if ui.quiet() and not to_log:  # -q hides what only says how things are going (clig.dev, Output)
        handler.setLevel(logging.WARNING)
    handlers: list[logging.Handler] = [handler]
    if log is not None and not to_log:
        files.make_dir(log.parent)
        to_file = LogFile(log, encoding="utf-8")
        to_file.setFormatter(LOG_FORMAT)
        handlers.append(to_file)
    logging.basicConfig(level=logging.INFO, handlers=handlers)


def same_file(stream: IO[str] | None, path: Path) -> bool:
    """Whether `stream` writes to the file at `path`. Not when either is missing, or the stream has no file."""
    if stream is None:
        return False
    try:
        return os.path.samestat(os.fstat(stream.fileno()), path.stat())
    except (AttributeError, OSError, ValueError):  # no fileno, a stream with no file or a closed one, no file yet
        return False
