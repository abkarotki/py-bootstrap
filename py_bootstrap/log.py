"""The logging of the package: its one logger and the setup of the tool.

The modules write to `get_logger()` and configure nothing; a library user
owns the handlers. The command line calls `configure` once per run.
"""

import logging
import sys

NAME = "py_bootstrap"
LEVELS = (logging.WARNING, logging.INFO, logging.DEBUG)


def get_logger() -> logging.Logger:
    """The logger of the package."""
    return logging.getLogger(NAME)


def configure(verbosity: int) -> None:
    """Log to stderr as `LEVEL: message`.

    0 is WARNING, 1 INFO, 2 and more DEBUG; a negative number is 0. The
    handlers of the logger are replaced, so a second call does not double the
    lines; nothing is undone afterwards, the process ends with the run.
    """
    logger = get_logger()
    logger.setLevel(LEVELS[max(0, min(verbosity, len(LEVELS) - 1))])
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.handlers[:] = [handler]
