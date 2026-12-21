"""The logging of the package: its one logger and the setup of the tool.

The modules write to `get_logger()` and configure nothing; a library user
owns the handlers. The command line calls `use_verbosity` around a run.
"""

import contextlib
import logging
import sys
from collections.abc import Iterator

NAME = "py_bootstrap"
LEVELS = (logging.WARNING, logging.INFO, logging.DEBUG)


def get_logger() -> logging.Logger:
    """The logger of the package."""
    return logging.getLogger(NAME)


@contextlib.contextmanager
def use_verbosity(verbosity: int) -> Iterator[logging.Logger]:
    """Log to stderr as `LEVEL: message` while the block runs.

    0 is WARNING, 1 INFO, 2 and more DEBUG; a negative number is 0. On exit
    the handlers are put back as they were; the level stays as set, since
    the process ends with the run.
    """
    logger = get_logger()
    handlers = list(logger.handlers)
    logger.setLevel(LEVELS[max(0, min(verbosity, len(LEVELS) - 1))])
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.handlers[:] = [handler]
    try:
        yield logger
    finally:
        logger.handlers[:] = handlers
