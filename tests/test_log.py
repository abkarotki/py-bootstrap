"""Tests of `py_bootstrap.log`: the one logger and its setup."""

import contextlib
import io
import logging
import unittest

from py_bootstrap import log
from tests import helpers


class GetLoggerTestCase(unittest.TestCase):
    def test_it_is_the_logger_of_the_package(self) -> None:
        self.assertIs(log.get_logger(), logging.getLogger("py_bootstrap"))
        self.assertEqual(log.NAME, "py_bootstrap")


class UseVerbosityTestCase(unittest.TestCase):
    def setUp(self) -> None:
        helpers.isolate_logging(self)

    def test_the_levels_follow_the_verbosity(self) -> None:
        for verbosity, level in (
            (-3, logging.WARNING),
            (0, logging.WARNING),
            (1, logging.INFO),
            (2, logging.DEBUG),
            (9, logging.DEBUG),
        ):
            with self.subTest(verbosity=verbosity):
                with log.use_verbosity(verbosity) as logger:
                    self.assertIs(logger, log.get_logger())
                    self.assertEqual(logger.level, level)

    def test_it_logs_to_stderr_as_level_and_message(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with log.use_verbosity(1) as logger:
                logger.info("hello %s", "there")
                logger.debug("hidden")
        self.assertEqual(err.getvalue(), "INFO: hello there\n")

    def test_the_handlers_are_put_back_even_after_an_error(self) -> None:
        logger = log.get_logger()
        before = list(logger.handlers)
        with self.assertRaises(RuntimeError):
            with log.use_verbosity(2):
                self.assertEqual(len(logger.handlers), 1)
                raise RuntimeError("boom")
        self.assertEqual(logger.handlers, before)


if __name__ == "__main__":
    unittest.main()
