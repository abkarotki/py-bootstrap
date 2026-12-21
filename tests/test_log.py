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


class ConfigureTestCase(unittest.TestCase):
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
                log.configure(verbosity)
                self.assertEqual(log.get_logger().getEffectiveLevel(), level)

    def test_it_logs_to_stderr_as_level_and_message(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            log.configure(1)
            log.get_logger().info("hello %s", "there")
            log.get_logger().debug("hidden")
        self.assertEqual(err.getvalue(), "INFO: hello there\n")

    def test_a_second_call_does_not_double_the_lines(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            log.configure(1)
            log.configure(2)
            log.get_logger().debug("once")
        self.assertEqual(err.getvalue(), "DEBUG: once\n")
        self.assertEqual(len(logging.getLogger().handlers), 1)

    def test_the_lines_of_another_logger_are_shown_too(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            log.configure(1)
            logging.getLogger("a_plugin").info("from a plugin")
        self.assertEqual(err.getvalue(), "INFO: from a plugin\n")


if __name__ == "__main__":
    unittest.main()
