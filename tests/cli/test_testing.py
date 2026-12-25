"""The command `test`: the contract of a bootstrap on the command line."""

import argparse
import contextlib
import io
import os
import sys
import unittest
from collections.abc import Sequence
from unittest import mock

from py_bootstrap.__main__ import main
from py_bootstrap.cli.parsers import COMMANDS, build_parser
from py_bootstrap.cli.testing import COMMAND, prepare_cli_parser, run
from py_bootstrap.discovery import load
from py_bootstrap.params import NameParams
from tests.helpers import (
    FIXTURES,
    chdir,
    forbid_entry_points,
    isolate_logging,
    make_tmp,
    purge_path_modules,
)
from tests.helpers import run as run_main
from tests.helpers import use_domains, write_bootstrap

ENTITY = str(FIXTURES / "entity")


def run_exit(argv: Sequence[str]) -> tuple[int, str, str]:
    """`main(argv)` that ends in argparse's `SystemExit`: its code and text."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main(argv)
    return int(caught.exception.code or 0), out.getvalue(), err.getvalue()


class TestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.cwd = make_tmp(self)
        chdir(self, self.cwd)


class CommandTestCase(TestCase):
    def test_the_command_is_in_the_map_with_its_help(self) -> None:
        self.assertIs(COMMANDS["test"], COMMAND)
        self.assertTrue(COMMAND.cli_help)
        self.assertTrue(COMMAND.needs_reference)
        self.assertIn(COMMAND.cli_help, build_parser().format_help())

    def test_the_parser_takes_the_reference(self) -> None:
        parser = argparse.ArgumentParser(prog="test")
        prepare_cli_parser(parser, None)

        self.assertEqual(parser.parse_args(["ref"]).reference, "ref")

    def test_the_parser_of_a_target_has_its_params_and_no_destination(
        self,
    ) -> None:
        parser = argparse.ArgumentParser(prog="test")
        prepare_cli_parser(parser, load(ENTITY))

        namespace = parser.parse_args([ENTITY, "--name", "x"])
        self.assertEqual(namespace.name, "x")
        for option in ("--dest", "--force"):
            with self.subTest(option=option):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        parser.parse_args([ENTITY, "--name", "x", option, "x"])

    def test_building_the_parser_loads_no_plugin(self) -> None:
        use_domains(self, [("explodes", "tstdom_explodes")])
        forbid_entry_points(self)

        build_parser().parse_args(["test", "explodes/x"])

        self.assertNotIn("tstdom_explodes", sys.modules)

    def test_run_prints_ok_with_the_id_and_returns_0(self) -> None:
        namespace = argparse.Namespace(reference=ENTITY, name="order")
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            code = run(namespace, load(ENTITY))

        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), f"{load(ENTITY).id}: ok\n")


class MainTestCase(TestCase):
    def test_a_good_bootstrap_prints_ok_and_exits_with_0(self) -> None:
        code, out, err = run_main(["test", ENTITY, "--name", "order"])

        self.assertEqual(code, 0)
        self.assertEqual(out, f"{load(ENTITY).id}: ok\n")
        self.assertEqual(err, "")

    def test_a_good_bootstrap_of_a_domain_by_an_id(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        code, out, err = run_main(["test", "good/entity", "--name", "order"])

        self.assertEqual(code, 0)
        self.assertEqual(out, "good/entity: ok\n")
        self.assertEqual(err, "")

    def test_a_bootstrap_with_problems_prints_a_line_each_and_exits_with_1(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@CLASS_NAEM@"},
            'lonely_param = Param("x")',
        )

        code, out, _ = run_main(["test", str(root)])

        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertTrue(out.endswith("\n"))
        self.assertGreaterEqual(len(lines), 2)
        self.assertTrue(any("CLASS_NAEM" in line for line in lines))
        self.assertTrue(any("lonely_param" in line for line in lines))
        self.assertNotIn(": ok", out)

    def test_a_typo_is_a_problem_line(self) -> None:
        code, out, _ = run_main(["test", str(FIXTURES / "typo"), "--name", "x"])

        self.assertEqual(code, 1)
        self.assertIn("CLASS_NAEM", out)

    def test_a_bootstrap_that_cannot_be_loaded_is_the_usual_error(
        self,
    ) -> None:
        code, out, err = run_main(["test", str(FIXTURES / "broken_raises")])

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("boom", err)

    def test_an_unknown_id_is_the_usual_error(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        code, out, err = run_main(["test", "good/nothing"])

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("good/nothing", err)

    def test_a_missing_directory_is_the_usual_error(self) -> None:
        code, out, err = run_main(["test", "./nothing_here"])

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("nothing_here", err)

    def test_a_relative_path_reference_works(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"}, name="mine")
        chdir(self, root.parent)

        code, out, err = run_main(["test", "./mine"])

        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(": ok\n"))

    def test_the_current_directory_as_a_reference_works(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})
        chdir(self, root)

        code, out, err = run_main(["test", "./"])

        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(": ok\n"))

    def test_a_missing_required_param_is_a_usage_error(self) -> None:
        code, out, err = run_exit(["test", ENTITY])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("--name", err)

    def test_a_bad_value_is_a_usage_error(self) -> None:
        code, _, err = run_exit(["test", ENTITY, "--name", "../../etc"])

        self.assertEqual(code, 2)
        self.assertIn(NameParams.name.pattern, err)

    def test_the_help_of_a_target_lists_its_params(self) -> None:
        code, out, _ = run_exit(["test", ENTITY, "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--name", out)

    def test_there_is_no_dest_or_force_option(self) -> None:
        for option in (["--dest", "x"], ["--force"]):
            with self.subTest(option=option):
                code, _, err = run_exit(
                    ["test", ENTITY, "--name", "order", *option]
                )

                self.assertEqual(code, 2)
                self.assertIn("unrecognized", err)
                self.assertNotIn("--name", err)  # that one is accepted

    def test_nothing_is_written_to_the_current_directory(self) -> None:
        run_main(["test", ENTITY, "--name", "order"])
        run_main(["test", str(FIXTURES / "typo"), "--name", "x"])
        run_exit(["test", ENTITY])

        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_the_verbose_option_still_works(self) -> None:
        code, out, err = run_main(["-v", "test", ENTITY, "--name", "order"])

        self.assertEqual(code, 0)
        self.assertEqual(out, f"{load(ENTITY).id}: ok\n")
        self.assertNotEqual(err, "")


class FaultyTargetTestCase(TestCase):
    """`describe` fails on the target (a placeholder that is not declared):
    the declared params are options, all optional."""

    def faulty(self) -> str:
        return str(
            write_bootstrap(
                self,
                {"a.txt.tmpl": "@WIDGET_LABEL@ @CLASS_NAEM@"},
                'widget_label = Param(pattern=r"[a-z]+")',
            )
        )

    def test_no_params_is_a_report_and_no_usage_error(self) -> None:
        code, out, _ = run_main(["test", self.faulty()])

        self.assertEqual(code, 1)
        self.assertTrue(any("CLASS_NAEM" in line for line in out.splitlines()))

    def test_a_required_param_with_no_value_is_no_usage_error(self) -> None:
        code, out, err = run_main(["test", self.faulty()])

        self.assertEqual(code, 1)
        self.assertNotIn("usage", err)
        self.assertTrue(any("CLASS_NAEM" in line for line in out.splitlines()))

    def test_a_declared_param_is_an_option(self) -> None:
        code, out, _ = run_main(["test", self.faulty(), "--widget-label", "ab"])

        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertTrue(any("CLASS_NAEM" in line for line in lines))
        self.assertFalse(any("widget_label" in line for line in lines))

    def test_the_typo_fixture_with_its_params_is_a_report_too(self) -> None:
        code, out, _ = run_main(["test", str(FIXTURES / "typo")])
        code_given, out_given, _ = run_main(
            ["test", str(FIXTURES / "typo"), "--name", "x"]
        )

        self.assertEqual((code, code_given), (1, 1))
        self.assertIn("CLASS_NAEM", out)
        self.assertIn("CLASS_NAEM", out_given)

    def test_the_help_works_and_lists_the_declared_params(self) -> None:
        code, out, _ = run_exit(["test", self.faulty(), "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--widget-label", out)

    def test_nothing_is_written_to_the_current_directory(self) -> None:
        run_main(["test", self.faulty()])

        self.assertEqual(list(self.cwd.iterdir()), [])


class NonStrValueTestCase(TestCase):
    def test_it_is_one_problem_line_and_no_traceback(self) -> None:
        targets = {
            "computed": ("@computed\ndef count(self) -> str:\n    return 3\n"),
            "default": "count = Param(lambda p: 3)",
        }
        for kind, body in targets.items():
            with self.subTest(kind=kind):
                root = write_bootstrap(
                    self, {"a.txt.tmpl": "n=@COUNT@"}, body, name=kind
                )

                code, out, err = run_main(["test", str(root)])

                self.assertEqual(code, 1)
                self.assertEqual(err, "")
                lines = out.splitlines()
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith(load(root).id), lines[0])
                self.assertIn("count", lines[0])
                self.assertIn("int", lines[0])


class DeprecatedTestCase(TestCase):
    def test_a_deprecated_value_is_a_warning_on_stderr_and_the_test_passes(
        self,
    ) -> None:
        purge_path_modules(self)

        code, out, err = run_main(
            ["test", str(FIXTURES / "deprecated_includer")]
        )

        self.assertEqual(code, 0)
        self.assertIn("WARNING: @OLD@ is deprecated: use @NEW@", err)

    def test_the_help_marks_a_deprecated_param(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@ @FRESH@"},
            "old = Param('x', pattern='[a-z]+', cli_help='was it',"
            " deprecated='use --fresh')\n"
            "fresh = Param('y', cli_help='is it')",
        )

        code, out, _ = run_exit(["test", str(root), "--help"])

        lines = {
            line.split()[0]: line for line in out.splitlines() if "--" in line
        }
        self.assertEqual(code, 0)
        self.assertIn(
            "was it (pattern: [a-z]+) (deprecated: use --fresh)", lines["--old"]
        )
        self.assertNotIn("deprecated", lines["--fresh"])
