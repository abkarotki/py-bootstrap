import argparse
import contextlib
import io
import os
import sys
import unittest
from collections.abc import Sequence
from unittest import mock

from py_bootstrap import errors
from py_bootstrap.__main__ import main
from py_bootstrap.cli import COMMANDS, build_parser, build_target_parser
from py_bootstrap.cli.common import read_params
from py_bootstrap.cli.parsers import make_parser
from py_bootstrap.discovery import load
from py_bootstrap.params import NameParams
from py_bootstrap.plan import describe as plan_describe
from tests.helpers import (
    FIXTURES,
    forbid_entry_points,
    isolate_git,
    make_tmp,
    purge_path_modules,
    use_domains,
    write_bootstrap,
    write_files,
)

ENTITY = str(FIXTURES / "entity")
GIT = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"


def run_exit(argv: Sequence[str]) -> tuple[int, str, str]:
    """`main(argv)` that ends in argparse's `SystemExit`: its code and text."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main(argv)
    return int(caught.exception.code or 0), out.getvalue(), err.getvalue()


class BuildParserTestCase(unittest.TestCase):
    def test_the_static_part_of_the_line(self) -> None:
        parser = build_parser()

        namespace, _ = parser.parse_known_args(
            [
                "-vv",
                "build",
                "--dest",
                "/d",
                "--force",
                "--dry-run",
                "py/library",
                "--name",
                "x",
            ]
        )

        self.assertEqual(namespace.reference, "py/library")
        self.assertEqual(str(namespace.dest), "/d")
        self.assertTrue(namespace.force)
        self.assertTrue(namespace.dry_run)
        self.assertFalse(namespace.skip_existing)

    def test_the_defaults(self) -> None:
        namespace, _ = build_parser().parse_known_args(["build", "py/library"])

        self.assertEqual(
            os.path.realpath(namespace.dest), os.path.realpath(".")
        )
        self.assertFalse(namespace.force)
        self.assertFalse(namespace.dry_run)
        self.assertFalse(namespace.skip_existing)

    def test_the_skip_existing_option(self) -> None:
        namespace, _ = build_parser().parse_known_args(
            ["build", "--skip-existing", "py/library"]
        )

        self.assertTrue(namespace.skip_existing)

    def test_the_params_are_left_for_the_second_phase(self) -> None:
        parser = build_parser()

        namespace = parser.parse_args(
            ["build", "py/library", "--name", "x", "--help", "--colour"]
        )

        self.assertEqual(namespace.reference, "py/library")

    def test_force_and_skip_existing_exclude_each_other(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                build_parser().parse_args(
                    ["build", "--force", "--skip-existing", "py/library"]
                )

        self.assertEqual(caught.exception.code, 2)
        self.assertIn("not allowed with", err.getvalue())

    def test_a_reference_is_required(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                build_parser().parse_known_args(["build"])

        self.assertEqual(caught.exception.code, 2)

    def test_the_global_verbosity_options_are_accepted_before_the_command(
        self,
    ) -> None:
        for options in (
            [],
            ["-v"],
            ["-vv"],
            ["-vvv"],
            ["--verbosity=0"],
            ["--verbosity=1"],
            ["--verbosity=2"],
            ["--verbosity=3"],
        ):
            with self.subTest(options=options):
                namespace, _ = build_parser().parse_known_args(
                    [*options, "build", "x/y"]
                )

                self.assertEqual(namespace.reference, "x/y")

    def test_a_level_that_is_not_a_number_is_a_usage_error(self) -> None:
        for option in ("--verbosity=LOUD", "--verbosity=DEBUG"):
            with self.subTest(option=option):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as caught:
                        build_parser().parse_known_args(
                            [option, "build", "x/y"]
                        )

                self.assertEqual(caught.exception.code, 2)

    def test_the_help_without_a_reference_points_to_the_bootstrap(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                build_parser().parse_known_args(["build", "--help"])

        self.assertEqual(caught.exception.code, 0)
        self.assertIn("params depend on the bootstrap", out.getvalue())
        self.assertIn("--dry-run", out.getvalue())

    def test_building_the_parser_loads_no_plugin(self) -> None:
        use_domains(self, [("explodes", "tstdom_explodes")])
        forbid_entry_points(self)

        build_parser()

        self.assertNotIn("tstdom_explodes", sys.modules)


class BuildTargetParserTestCase(unittest.TestCase):
    def parse(self, reference: str, *line: str) -> argparse.Namespace:
        return build_target_parser(reference).parse_args(
            ["build", reference, *line]
        )

    def test_the_params_of_the_bootstrap_are_options(self) -> None:
        namespace = self.parse(ENTITY, "--name", "order")

        self.assertEqual(namespace.name, "order")
        self.assertEqual(namespace.reference, ENTITY)

    def test_the_options_of_the_function_still_work(self) -> None:
        namespace = self.parse(
            ENTITY, "--dry-run", "--dest", "/d", "--name", "x"
        )

        self.assertTrue(namespace.dry_run)
        self.assertEqual(str(namespace.dest), "/d")

    def test_a_required_param_is_required(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as caught:
                self.parse(ENTITY)

        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--name", err.getvalue())

    def test_a_value_that_does_not_match_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as caught:
                self.parse(ENTITY, "--name", "../../etc")

        self.assertEqual(caught.exception.code, 2)
        self.assertIn(NameParams.name.pattern, err.getvalue())

    def test_a_derived_value_is_not_an_option(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                self.parse(ENTITY, "--name", "x", "--class-name", "Y")

        self.assertEqual(caught.exception.code, 2)

    def test_a_param_that_nothing_uses_is_not_an_option(self) -> None:
        isolate_git(self, GIT)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                self.parse(str(FIXTURES / "author"), "--name", "x")

        self.assertEqual(caught.exception.code, 2)

    def test_an_optional_param_is_not_required(self) -> None:
        namespace = self.parse(str(FIXTURES / "command"), "--name", "x")

        self.assertEqual(
            read_params(namespace, NameParams.options()), {"name": "x"}
        )

    def test_a_bootstrap_that_cannot_be_loaded_is_a_broken_bootstrap(
        self,
    ) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            build_target_parser(str(FIXTURES / "broken_raises"))

    def test_a_bootstrap_that_is_not_there_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            build_target_parser(str(FIXTURES / "nowhere"))

    def test_the_help_shows_the_description_the_params_and_the_files(
        self,
    ) -> None:
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                build_target_parser(ENTITY).parse_args(
                    ["build", ENTITY, "--help"]
                )

        text = out.getvalue()
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("Entity of an ingot", text)
        self.assertIn("--name", text)
        self.assertIn(NameParams.name.cli_help, text)
        self.assertIn(NameParams.name.pattern, text)
        self.assertIn("--dry-run", text)
        self.assertRegex(text, r"\b4 files?\b|\bfiles?\W+4\b")

    def test_the_help_marks_the_required_and_shows_no_default_value(
        self,
    ) -> None:
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        purge_path_modules(self)
        root = write_files(
            make_tmp(self) / "pyver",
            {
                "__init__.py": (
                    "from py_bootstrap.params import Param, Params\n\n"
                    'DESCRIPTION = "Versions"\n\n\n'
                    "class Params(Params):\n"
                    "    owner = Param(cli_help='who owns it')\n"
                    "    python = Param('3.13.7', pattern=r'3\\.\\d+\\.\\d+')\n"
                ),
                "a.txt.tmpl": "@OWNER@ @PYTHON@\n",
                "b.txt": "b",
            },
        )
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                build_target_parser(str(root)).parse_args(
                    ["build", str(root), "--help"]
                )

        text = out.getvalue()
        usage = text.split("\n\n")[0]
        self.assertRegex(usage, r"(?<!\[)--owner OWNER")
        self.assertIn("[--python PYTHON]", usage)
        self.assertIn("who owns it", text)
        self.assertIn("--python", text)
        self.assertNotIn("3.13.7", text)
        self.assertRegex(text, r"\b2 files?\b|\bfiles?\W+2\b")

    def test_the_help_shows_no_value_of_a_default(self) -> None:
        isolate_git(self, GIT)
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        reference = str(FIXTURES / "author")
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                build_target_parser(reference).parse_args(
                    ["build", reference, "--help"]
                )

        self.assertEqual(caught.exception.code, 0)
        self.assertIn("--author-email", out.getvalue())
        self.assertNotIn("Ann Lee", out.getvalue())
        self.assertNotIn("ann@example.com", out.getvalue())

    def help_of_author(self) -> str:
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        reference = str(FIXTURES / "author")
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                build_target_parser(reference).parse_args(
                    ["build", reference, "--help"]
                )

        return out.getvalue()

    def test_the_help_shows_where_a_derived_default_comes_from(self) -> None:
        isolate_git(self, GIT)

        text = self.help_of_author()

        self.assertIn("(default: git config user.name)", text)
        self.assertIn("(default: git config user.email)", text)

    def test_the_help_says_why_a_param_is_required(self) -> None:
        isolate_git(self, None)

        text = self.help_of_author()

        self.assertIn("(required: git config user.name is not set)", text)
        self.assertIn("(required: git config user.email is not set)", text)
        usage = text.split("\n\n")[0]
        self.assertRegex(usage, r"(?<!\[)--author AUTHOR")

    def test_the_help_needs_no_git_config(self) -> None:
        isolate_git(self, None)
        reference = str(FIXTURES / "author")

        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                build_target_parser(reference).parse_args(
                    ["build", reference, "--help"]
                )

        self.assertEqual(caught.exception.code, 0)

    def test_the_help_marks_a_deprecated_param_after_its_other_notes(
        self,
    ) -> None:
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@ @FRESH@ @DER@"},
            "old = Param('x', pattern='[a-z]+', cli_help='was it',"
            " deprecated='use --fresh')\n"
            "fresh = Param('y', cli_help='is it')\n"
            "der = Param(lambda p: 'd', cli_help='how',"
            " deprecated='use --fresh')",
        )
        out = io.StringIO()

        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                build_target_parser(str(root)).parse_args(
                    ["build", str(root), "--help"]
                )

        lines = {
            line.split()[0]: line
            for line in out.getvalue().splitlines()
            if line.strip().startswith(("--old ", "--fresh ", "--der "))
        }
        self.assertIn(
            "was it (pattern: [a-z]+) (deprecated: use --fresh)", lines["--old"]
        )
        self.assertNotIn("deprecated", lines["--fresh"])
        self.assertIn(
            "how (default: derived) (deprecated: use --fresh)", lines["--der"]
        )

    def test_a_bootstrap_of_a_domain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        namespace = self.parse("good/entity", "--name", "order")

        self.assertEqual(namespace.name, "order")


class TargetCommandTestCase(unittest.TestCase):
    """The bootstrap goes to the sub-parser of `command` alone."""

    def probe_count(
        self, command: str | None
    ) -> tuple[int, argparse.Namespace]:
        bootstrap = load(ENTITY)
        with mock.patch(
            "py_bootstrap.cli.building.describe", wraps=plan_describe
        ) as probe:
            parser = make_parser(bootstrap, command)
            namespace = parser.parse_args(["build", ENTITY, "--name", "x"])
        return probe.call_count, namespace

    def test_a_describe_target_leaves_build_with_the_rest_of_the_line(
        self,
    ) -> None:
        count, namespace = self.probe_count("describe")

        self.assertEqual(namespace.params, ["--name", "x"])
        self.assertFalse(hasattr(namespace, "name"))
        self.assertEqual(count, 0)

    def test_a_build_target_has_the_params_as_options(self) -> None:
        count, namespace = self.probe_count("build")

        self.assertEqual(namespace.name, "x")
        self.assertEqual(count, 1)

    def test_build_target_parser_takes_the_command(self) -> None:
        parser = build_target_parser(ENTITY, "describe")

        namespace = parser.parse_args(["build", ENTITY, "--name", "x"])

        self.assertEqual(namespace.params, ["--name", "x"])

    def test_the_default_command_of_build_target_parser_is_build(self) -> None:
        namespace = build_target_parser(ENTITY).parse_args(
            ["build", ENTITY, "--name", "x"]
        )

        self.assertEqual(namespace.name, "x")

    def test_a_describe_parser_takes_no_param_either_way(self) -> None:
        for command in ("describe", "build", "list"):
            with self.subTest(command=command):
                parser = make_parser(load(ENTITY), command)

                namespace = parser.parse_args(["describe", ENTITY])

                self.assertEqual(namespace.reference, ENTITY)
                self.assertFalse(hasattr(namespace, "name"))

    def test_no_command_or_an_unknown_one_gives_the_bootstrap_to_none(
        self,
    ) -> None:
        for command in (None, "nothing"):
            with self.subTest(command=command):
                count, namespace = self.probe_count(command)

                self.assertEqual(namespace.params, ["--name", "x"])
                self.assertEqual(count, 0)

    def test_without_a_bootstrap_the_command_is_ignored(self) -> None:
        for command in (None, "build", "nothing"):
            with self.subTest(command=command):
                namespace = make_parser(None, command).parse_args(
                    ["build", ENTITY, "--name", "x"]
                )

                self.assertEqual(namespace.params, ["--name", "x"])


class ListParserTestCase(unittest.TestCase):
    def test_list_has_the_text_output_by_default(self) -> None:
        parser = build_parser()

        self.assertEqual(parser.parse_args(["list"]).output, "text")
        self.assertEqual(
            parser.parse_args(["list", "--output", "text"]).output, "text"
        )
        self.assertEqual(
            parser.parse_args(["list", "--output", "json"]).output, "json"
        )
        self.assertEqual(
            parser.parse_args(["list", "--output=json"]).output, "json"
        )

    def test_another_output_is_a_usage_error(self) -> None:
        for value in ("pretty", "JSON", ""):
            with self.subTest(value=value):
                code, out, err = run_exit(["list", "--output", value])

                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("--output", err)
                self.assertIn("invalid choice", err)

    def test_the_old_json_flag_is_gone(self) -> None:
        code, _, err = run_exit(["list", "--json"])

        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments", err)

    def test_a_missing_value_of_output_is_a_usage_error(self) -> None:
        code, _, err = run_exit(["list", "--output"])

        self.assertEqual(code, 2)
        self.assertIn("expected one argument", err)

    def test_list_takes_no_reference(self) -> None:
        code, _, err = run_exit(["list", "ingots/entity"])

        self.assertEqual(code, 2)
        self.assertIn("unrecognized", err)

    def test_list_has_no_option_of_build(self) -> None:
        for option in ("--dest", "--force", "--dry-run"):
            with self.subTest(option=option):
                code, _, err = run_exit(["list", option])

                self.assertEqual(code, 2)
                self.assertIn("unrecognized arguments", err)

    def test_the_help_of_list_shows_the_output_choices(self) -> None:
        code, out, _ = run_exit(["list", "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--output", out)
        self.assertIn("text", out)
        self.assertIn("json", out)
        self.assertNotIn("--json", out)

    def test_the_help_of_the_tool_names_list(self) -> None:
        _, out, _ = run_exit(["--help"])

        commands = out.split("positional arguments:")[1].split("options:")[0]
        self.assertRegex(commands, r"(?m)^\s+list\s+\S")

    def test_building_the_parser_loads_no_plugin_for_list(self) -> None:
        use_domains(self, [("explodes", "tstdom_explodes")])
        forbid_entry_points(self)

        build_parser().parse_args(["list", "--output", "json"])

        self.assertNotIn("tstdom_explodes", sys.modules)


class CommandsTestCase(unittest.TestCase):
    def test_every_command_of_the_map_is_a_subparser_with_its_help(
        self,
    ) -> None:
        text = build_parser().format_help()

        for name, command in COMMANDS.items():
            with self.subTest(name=name):
                self.assertIn(name, text)
                self.assertIn(command.cli_help, text)

    def test_build_describe_export_and_test_need_a_reference(self) -> None:
        self.assertEqual(
            {name for name, c in COMMANDS.items() if c.needs_reference},
            {"build", "describe", "export", "test"},
        )

    def test_a_command_outside_the_map_is_a_usage_error(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                build_parser().parse_args(["nosuch"])

        self.assertEqual(caught.exception.code, 2)
        self.assertIn("nosuch", err.getvalue())


class ExportParserTestCase(unittest.TestCase):
    def test_an_export_target_gives_build_the_rest_of_the_line(self) -> None:
        bootstrap = load(ENTITY)
        with mock.patch(
            "py_bootstrap.cli.building.describe", wraps=plan_describe
        ) as probe:
            parser = make_parser(bootstrap, "export")
            namespace = parser.parse_args(["build", ENTITY, "--name", "x"])

        self.assertEqual(namespace.params, ["--name", "x"])
        self.assertEqual(probe.call_count, 0)

    def test_no_param_follows_the_reference_in_either_phase(self) -> None:
        for command in ("export", "build", None):
            with self.subTest(command=command):
                parser = make_parser(load(ENTITY), command)
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as caught:
                        parser.parse_args(["export", ENTITY, "--name", "x"])

                self.assertEqual(caught.exception.code, 2)
