import argparse
import contextlib
import io
import unittest
from pathlib import Path

from py_bootstrap import errors
from py_bootstrap.cli.common import Command
from py_bootstrap.cli.exporting import COMMAND, prepare_cli_parser, run
from py_bootstrap.discovery import load
from py_bootstrap.export import export
from tests.helpers import make_tmp, write_bootstrap


def parse(*argv: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="export")
    prepare_cli_parser(parser, None)
    return parser.parse_args(list(argv))


class PrepareCliParserTestCase(unittest.TestCase):
    def test_the_defaults(self) -> None:
        namespace = parse("ref")

        self.assertEqual(namespace.reference, "ref")
        self.assertIsNone(namespace.dest)
        self.assertIs(namespace.force, False)
        self.assertIs(namespace.dry_run, False)

    def test_the_options(self) -> None:
        namespace = parse("--dest", "d", "--force", "--dry-run", "ref")

        self.assertEqual(namespace.dest, Path("d"))
        self.assertTrue(namespace.force)
        self.assertTrue(namespace.dry_run)

    def test_the_command_is_data_of_this_module(self) -> None:
        self.assertIsInstance(COMMAND, Command)
        self.assertIs(COMMAND.run, run)
        self.assertIs(COMMAND.prepare_cli_parser, prepare_cli_parser)


class RunTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = write_bootstrap(self, {"a.txt": "a"})
        self.dest = make_tmp(self) / "out"

    def run_command(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        namespace = parse(*argv, str(self.root))
        with contextlib.redirect_stdout(out):
            code = run(namespace, load(self.root))
        return code, out.getvalue()

    def test_it_prints_the_written_paths_one_per_line_and_returns_0(
        self,
    ) -> None:
        code, out = self.run_command("--dest", str(self.dest))

        self.assertEqual(code, 0)
        self.assertEqual(
            out, f"{self.dest / '__init__.py'}\n{self.dest / 'a.txt'}\n"
        )
        self.assertEqual((self.dest / "a.txt").read_text(), "a")

    def test_a_dry_run_prints_and_writes_nothing(self) -> None:
        code, out = self.run_command("--dest", str(self.dest), "--dry-run")

        self.assertEqual(code, 0)
        self.assertEqual(
            out, f"{self.dest / '__init__.py'}\n{self.dest / 'a.txt'}\n"
        )
        self.assertFalse(self.dest.exists())

    def test_force_is_passed_on(self) -> None:
        export(self.root, self.dest)

        with self.assertRaises(errors.ConflictError):
            self.run_command("--dest", str(self.dest))
        code, _ = self.run_command("--dest", str(self.dest), "--force")

        self.assertEqual(code, 0)
