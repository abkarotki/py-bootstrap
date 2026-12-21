"""The logging of the package: its one logger and the setup of the tool.

The modules write to `get_logger()` and configure nothing; a library user
owns the handlers. The command line calls `configure` once per run; the
command owns the process, so it sets up the root logger.
"""

import logging

NAME = "py_bootstrap"
LEVELS = (logging.WARNING, logging.INFO, logging.DEBUG)


def get_logger() -> logging.Logger:
    """The logger of the package."""
    return logging.getLogger(NAME)


def configure(verbosity: int) -> None:
    """Log to stderr as `LEVEL: message`, the lines of the plugins too.

    0 is WARNING, 1 INFO, 2 and more DEBUG; a negative number is 0. This is
    `logging.basicConfig` of the root logger with `force`, so the handlers
    that were there are replaced, a second call does not double the lines,
    and nothing is undone afterwards: the process ends with the run.
    """
    logging.basicConfig(
        level=LEVELS[max(0, min(verbosity, len(LEVELS) - 1))],
        format="%(levelname)s: %(message)s",
        force=True,
    )
