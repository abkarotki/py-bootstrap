__all__ = ("BaseBootstrapTestCase",)

import contextlib
import io
import typing as t
from unittest import TestCase

from py_bootstrap.scripts.bootstrap import main

if t.TYPE_CHECKING:
    ...


class BaseBootstrapTestCase(TestCase):
    def call_cli(self, *args: str) -> str:
        """Run the CLI expecting a clean exit and return its stdout."""
        mock_stdout = io.StringIO()
        with (
            self.assertRaises(SystemExit) as ctx,
            contextlib.redirect_stdout(mock_stdout),
        ):
            main(cli_args=list(args))

        assert ctx.exception.code in (0, None)
        return mock_stdout.getvalue()

    def call_failing_cli(self, *args: str) -> str:
        """Run the CLI expecting an argparse error and return its stderr."""
        mock_stderr = io.StringIO()
        with (
            self.assertRaises(SystemExit) as ctx,
            contextlib.redirect_stderr(mock_stderr),
        ):
            main(cli_args=list(args))

        assert ctx.exception.code == 2
        return mock_stderr.getvalue()
