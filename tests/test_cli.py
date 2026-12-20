import argparse
import contextlib
import io
import logging
import os
import sys
import unittest
from collections.abc import Sequence
from unittest import mock

from py_bootstrap import errors
from py_bootstrap.cli import (
    build_parser,
    build_target_parser,
    get_option_name,
    main,
    read_params,
    regexp_validator,
)
from py_bootstrap.params import NameParams, Param, Params
from tests.helpers import (
    FIXTURES,
    forbid_entry_points,
    isolate_git,
    isolate_logging,
    make_tmp,
    purge_path_modules,
    use_domains,
    write_bootstrap,
    write_files,
)

ENTITY = str(FIXTURES / "entity")
GIT = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"


def run(argv: Sequence[str]) -> tuple[int, str, str]:
    """`main(argv)`: the exit code, what it printed, what it complained of."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


def run_exit(argv: Sequence[str]) -> tuple[int, str, str]:
    """`main(argv)` that ends in argparse's `SystemExit`: its code and text."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main(argv)
    return int(caught.exception.code or 0), out.getvalue(), err.getvalue()


class OptionTestCase(unittest.TestCase):
    def test_the_option_of_a_param(self) -> None:
        class P(Params):
            author_email = Param("x")
            name = Param("x")

        self.assertEqual(get_option_name(P.author_email), "--author-email")
        self.assertEqual(get_option_name(P.name), "--name")

    def test_the_given_are_the_options_that_were_set(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(
            name="order", author_email=None, dest=".", force=True
        )

        self.assertEqual(read_params(namespace, P.options()), {"name": "order"})

    def test_an_empty_string_is_given_and_kept(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(name="order", author_email="")

        self.assertEqual(
            read_params(namespace, P.options()),
            {"name": "order", "author_email": ""},
        )

    def test_an_option_that_is_not_in_the_namespace_is_not_given(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(author_email="a@b.c")

        self.assertEqual(
            read_params(namespace, P.options()), {"author_email": "a@b.c"}
        )

    def test_the_options_of_the_function_are_not_params(self) -> None:
        namespace = argparse.Namespace(dest="d", reference="x", dry_run=True)

        self.assertEqual(read_params(namespace, NameParams.options()), {})


class RegexpValidatorTestCase(unittest.TestCase):
    def test_a_value_that_matches_the_whole_is_returned(self) -> None:
        self.assertEqual(
            regexp_validator(NameParams.name.pattern, "random-fish"),
            "random-fish",
        )

    def test_a_value_that_matches_only_in_part_is_refused(self) -> None:
        for value in ("order/../x", "../../etc", "order-", "Order", ""):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError) as caught:
                    regexp_validator(NameParams.name.pattern, value)

                self.assertIn(NameParams.name.pattern, str(caught.exception))

    def test_an_alternation_is_matched_as_a_whole(self) -> None:
        self.assertEqual(regexp_validator("a|b", "a"), "a")
        self.assertEqual(regexp_validator("a|b", "b"), "b")
        for value in ("ax", "xb", "ab"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    regexp_validator("a|b", value)

    def test_an_empty_pattern_accepts_any_value(self) -> None:
        self.assertEqual(regexp_validator("", "../any thing"), "../any thing")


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

    def test_the_help_needs_no_git_config(self) -> None:
        isolate_git(self, None)
        reference = str(FIXTURES / "author")

        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                build_target_parser(reference).parse_args(
                    ["build", reference, "--help"]
                )

        self.assertEqual(caught.exception.code, 0)

    def test_a_bootstrap_of_a_domain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        namespace = self.parse("good/entity", "--name", "order")

        self.assertEqual(namespace.name, "order")


class MainTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.dest = make_tmp(self) / "out"

    def test_a_build(self) -> None:
        code, out, err = run(
            ["build", "--dest", str(self.dest), ENTITY, "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(
            (self.dest / "order.py").read_text(), "class Order: ...\n"
        )
        self.assertEqual((self.dest / ".gitignore").read_text(), ".venv\n")

    def test_a_build_of_a_bootstrap_of_a_domain(self) -> None:
        use_domains(
            self, [("good", "tstdom_good"), ("explodes", "tstdom_explodes")]
        )

        code, _, _ = run(
            [
                "build",
                "--dest",
                str(self.dest),
                "good/entity",
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertTrue((self.dest / "order.py").exists())
        self.assertNotIn("tstdom_explodes", sys.modules)

    def test_a_build_by_path_reads_no_entry_point(self) -> None:
        forbid_entry_points(self)

        code, _, _ = run(
            ["build", "--dest", str(self.dest), ENTITY, "--name", "order"]
        )

        self.assertEqual(code, 0)

    def test_the_dry_run_prints_the_sorted_relative_paths_and_writes_nothing(
        self,
    ) -> None:
        code, out, _ = run(
            [
                "build",
                "--dry-run",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [".gitignore", "README.md", "docs/notes.txt", "order.py"],
        )
        self.assertFalse(self.dest.exists())

    def test_the_dry_run_reports_no_conflict(self) -> None:
        write_files(self.dest, {"order.py": "old\n"})

        code, out, err = run(
            [
                "build",
                "--dry-run",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertIn("order.py", out.splitlines())
        self.assertEqual(err, "")
        self.assertEqual((self.dest / "order.py").read_text(), "old\n")

    def test_an_existing_file_is_an_error_and_nothing_is_written(self) -> None:
        write_files(self.dest, {"order.py": "old\n"})

        code, out, err = run(
            ["build", "--dest", str(self.dest), ENTITY, "--name", "order"]
        )

        self.assertEqual(code, 1)
        self.assertIn("order.py", err)
        self.assertEqual((self.dest / "order.py").read_text(), "old\n")
        self.assertFalse((self.dest / "README.md").exists())

    def test_force_overwrites(self) -> None:
        write_files(self.dest, {"order.py": "old\n"})

        code, _, _ = run(
            [
                "build",
                "--force",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            (self.dest / "order.py").read_text(), "class Order: ...\n"
        )

    def test_skip_existing_keeps_the_files(self) -> None:
        write_files(self.dest, {"order.py": "old\n"})

        code, _, _ = run(
            [
                "build",
                "--skip-existing",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "order.py").read_text(), "old\n")
        self.assertTrue((self.dest / "README.md").exists())

    def test_a_missing_param_is_a_usage_error(self) -> None:
        code, _, err = run_exit(["build", "--dest", str(self.dest), ENTITY])

        self.assertEqual(code, 2)
        self.assertIn("--name", err)
        self.assertFalse(self.dest.exists())

    def test_a_bad_value_is_a_usage_error(self) -> None:
        code, _, err = run_exit(
            ["build", "--dest", str(self.dest), ENTITY, "--name", "../../etc"]
        )

        self.assertEqual(code, 2)
        self.assertIn(NameParams.name.pattern, err)
        self.assertFalse(self.dest.exists())

    def test_help_is_a_clean_exit(self) -> None:
        code, out, _ = run_exit(["build", ENTITY, "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--name", out)

    def test_no_arguments_is_a_usage_error(self) -> None:
        code, _, err = run_exit([])

        self.assertEqual(code, 2)
        self.assertIn("usage", err)

    def test_force_and_skip_existing_together_are_a_usage_error(self) -> None:
        code, _, err = run_exit(
            [
                "build",
                "--force",
                "--skip-existing",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 2)
        self.assertIn("not allowed with", err)
        self.assertFalse(self.dest.exists())

    def test_the_help_of_a_target_shows_its_params_after_the_reference(
        self,
    ) -> None:
        code, out, _ = run_exit(["build", ENTITY, "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--name", out)
        self.assertIn("Entity of an ingot", out)

    def test_the_help_of_the_tool(self) -> None:
        code, out, _ = run_exit(["--help"])

        self.assertEqual(code, 0)
        self.assertIn("build", out)

    def test_no_command_or_an_unknown_one_is_a_usage_error(self) -> None:
        code, _, _ = run_exit(["nothing", "x"])

        self.assertEqual(code, 2)

    def test_a_typo_in_a_template_is_an_error_with_its_place(self) -> None:
        code, out, err = run(
            [
                "build",
                "--dest",
                str(self.dest),
                str(FIXTURES / "typo"),
                "--name",
                "x",
            ]
        )

        self.assertEqual(code, 1)
        self.assertEqual(
            err, "a.txt.tmpl:2: unknown placeholder @CLASS_NAEM@\n"
        )
        self.assertEqual(out, "")
        self.assertFalse(self.dest.exists())

    def test_a_broken_bootstrap_prints_the_reason_and_gives_one(self) -> None:
        code, _, err = run(
            ["build", "--dest", str(self.dest), str(FIXTURES / "broken_raises")]
        )

        self.assertEqual(code, 1)
        self.assertIn("boom", err)
        self.assertFalse(self.dest.exists())

    def test_the_help_of_a_broken_bootstrap_gives_one(self) -> None:
        code, _, err = run(["build", str(FIXTURES / "broken_raises"), "--help"])

        self.assertEqual(code, 1)
        self.assertIn("boom", err)

    def test_an_unknown_bootstrap_names_the_id(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        code, _, err = run(["build", "good/nothing"])

        self.assertEqual(code, 1)
        self.assertIn("good/nothing", err)

    def test_a_bootstrap_of_a_broken_sibling_does_not_matter(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        code, _, err = run(["build", "good/broken"])
        self.assertEqual(code, 1)
        self.assertIn("boom", err)

        code, _, _ = run(
            [
                "build",
                "--dest",
                str(self.dest),
                "good/entity",
                "--name",
                "order",
            ]
        )
        self.assertEqual(code, 0)

    def test_the_author_comes_from_git_config_and_may_be_given(self) -> None:
        isolate_git(self, GIT)
        reference = str(FIXTURES / "author")

        code, _, _ = run(["build", "--dest", str(self.dest), reference])
        self.assertEqual(code, 0)
        self.assertEqual(
            (self.dest / "AUTHORS").read_text(), "Ann Lee <ann@example.com>\n"
        )

        code, _, _ = run(
            [
                "build",
                "--force",
                "--dest",
                str(self.dest),
                reference,
                "--author",
                "Bob",
                "--author-email",
                "bob@example.com",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            (self.dest / "AUTHORS").read_text(), "Bob <bob@example.com>\n"
        )

    def test_a_bootstrap_with_no_git_config_asks_for_the_author(self) -> None:
        isolate_git(self, None)

        code, _, err = run_exit(
            ["build", "--dest", str(self.dest), str(FIXTURES / "author")]
        )

        self.assertEqual(code, 2)
        self.assertIn("--author", err)
        self.assertFalse(self.dest.exists())


class VerbosityTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.dest = make_tmp(self) / "out"

    def build(self, *options: str) -> tuple[int, str, str]:
        return run(
            [*options, "build", "--dest", str(self.dest), ENTITY, "--name", "x"]
        )

    def level_after(self, *options: str) -> int:
        code, _, _ = self.build(*options)
        self.assertEqual(code, 0)
        return logging.getLogger("py_bootstrap").getEffectiveLevel()

    def test_the_default_is_warning(self) -> None:
        self.assertEqual(self.level_after(), logging.WARNING)

    def test_the_options_set_the_level(self) -> None:
        cases = {
            ("-v",): logging.INFO,
            ("--verbosity=1",): logging.INFO,
            ("-vv",): logging.DEBUG,
            ("--verbosity=2",): logging.DEBUG,
            ("-vvv",): logging.DEBUG,
            ("--verbosity=3",): logging.DEBUG,
            ("--verbosity=0",): logging.WARNING,
        }
        for options, level in cases.items():
            with self.subTest(options=options):
                self.dest = make_tmp(self) / "out"

                self.assertEqual(self.level_after(*options), level)

    def test_the_level_is_not_a_name(self) -> None:
        for option in ("--verbosity=DEBUG", "--verbosity=LOUD"):
            with self.subTest(option=option):
                code, _, err = run_exit(
                    [option, "build", "--dest", str(self.dest), ENTITY]
                )

                self.assertEqual(code, 2)
                self.assertIn("verbosity", err)

    def test_the_old_option_with_a_name_is_gone(self) -> None:
        code, _, _ = run_exit(
            ["--verbosity", "DEBUG", "build", "--dest", str(self.dest), ENTITY]
        )

        self.assertEqual(code, 2)

    def test_a_quiet_run_prints_nothing_to_stderr(self) -> None:
        code, _, err = self.build()

        self.assertEqual(code, 0)
        self.assertEqual(err, "")

    def test_info_logs_the_bootstrap_and_a_line_per_written_file(self) -> None:
        code, _, err = self.build("-v")

        self.assertEqual(code, 0)
        lines = err.splitlines()
        self.assertTrue(lines)
        for line in lines:
            self.assertTrue(line.startswith("INFO: "), line)
        self.assertTrue(any("entity" in line for line in lines), err)
        for name in ("x.py", ".gitignore", "README.md", "notes.txt"):
            with self.subTest(file=name):
                self.assertEqual(
                    len([line for line in lines if name in line]), 1, err
                )

    def test_debug_adds_its_lines_to_the_info_ones(self) -> None:
        code, _, err = self.build("-vv")

        self.assertEqual(code, 0)
        lines = err.splitlines()
        self.assertTrue(any(line.startswith("DEBUG: ") for line in lines), err)
        self.assertTrue(any(line.startswith("INFO: ") for line in lines), err)
        for line in lines:
            self.assertTrue(line.startswith(("INFO: ", "DEBUG: ")), line)

    def test_info_has_no_debug_lines(self) -> None:
        _, _, err = self.build("-v")

        self.assertNotIn("DEBUG: ", err)

    def test_a_dry_run_logs_the_bootstrap_and_writes_nothing(self) -> None:
        code, out, err = run(
            [
                "-v",
                "build",
                "--dry-run",
                "--dest",
                str(self.dest),
                ENTITY,
                "--name",
                "x",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [".gitignore", "README.md", "docs/notes.txt", "x.py"],
        )
        self.assertTrue(
            any(
                line.startswith("INFO: ") and "entity" in line
                for line in err.splitlines()
            ),
            err,
        )
        self.assertFalse(self.dest.exists())


class MainFailureWhileWritingTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.dest = make_tmp(self) / "out"

    def assert_clean_failure(self, code: int, err: str, *names: str) -> None:
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        for name in names:
            self.assertIn(name, err)

    def test_a_directory_that_is_a_file_gives_one_and_writes_nothing(
        self,
    ) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a", "pkg/z.txt": "z"})
        write_files(self.dest, {"pkg": "i am a file"})

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assert_clean_failure(code, err)
        self.assertFalse((self.dest / "a.txt").exists())

    def test_a_directory_where_a_file_goes_gives_one_with_force(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "new", "z.txt": "new"})
        write_files(self.dest, {"a.txt": "old"})
        (self.dest / "z.txt").mkdir()

        code, _, err = run(
            ["build", "--force", "--dest", str(self.dest), str(bootstrap)]
        )

        self.assert_clean_failure(code, err, "z.txt")
        self.assertEqual((self.dest / "a.txt").read_text(), "old")

    def test_a_destination_that_is_a_file_gives_one(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        write_files(self.dest.parent, {"out": "i am a file"})

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assert_clean_failure(code, err)
        self.assertEqual(self.dest.read_text(), "i am a file")

    def test_a_read_only_destination_gives_one_with_its_path(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root writes into a read-only directory")
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        self.dest.mkdir()
        self.dest.chmod(0o500)
        self.addCleanup(self.dest.chmod, 0o700)

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assert_clean_failure(code, err, str(self.dest))

    def test_an_os_error_while_writing_gives_one_not_a_traceback(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        self.enterContext(
            mock.patch(
                "pathlib.Path.write_bytes", side_effect=OSError("disk full")
            )
        )

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assert_clean_failure(code, err)


class MainSymlinkTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.dest = make_tmp(self) / "out"

    def test_a_symlink_to_a_directory_gives_one_naming_it(self) -> None:
        bootstrap = write_bootstrap(self, {"docs/a.md": "a"})
        os.symlink("docs", bootstrap / "linked-docs")

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("linked-docs", err)
        self.assertFalse(self.dest.exists())

    def test_a_dry_run_gives_one_too(self) -> None:
        bootstrap = write_bootstrap(self, {"docs/a.md": "a"})
        os.symlink("docs", bootstrap / "linked-docs")

        code, out, err = run(
            ["build", "--dry-run", "--dest", str(self.dest), str(bootstrap)]
        )

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("linked-docs", err)

    def test_a_broken_symlink_gives_one_naming_it(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        os.symlink("missing", bootstrap / "dangling.txt")

        code, _, err = run(["build", "--dest", str(self.dest), str(bootstrap)])

        self.assertEqual(code, 1)
        self.assertIn("dangling.txt", err)


class MainComputedFailureTestCase(unittest.TestCase):
    def test_a_computed_that_raises_gives_one_and_names_it(self) -> None:
        isolate_logging(self)
        dest = make_tmp(self) / "out"
        bootstrap = write_bootstrap(
            self,
            {"a.txt.tmpl": "@PYTHON_VERSION_MINOR@"},
            """
            python = Param("3")

            @computed
            def python_version_minor(self):
                return self.python.split(".")[1]
            """,
        )

        code, _, err = run(["build", "--dest", str(dest), str(bootstrap)])

        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("python_version_minor", err)
        self.assertFalse(dest.exists())


class HelpAndLineTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.enterContext(mock.patch.dict(os.environ, {"COLUMNS": "400"}))

    def test_the_usage_has_the_params_after_the_bootstrap(self) -> None:
        _, out, _ = run_exit(["build", ENTITY, "--help"])

        usage = " ".join(out.split("\n\n")[0].split())
        self.assertIn("<bootstrap>", usage)
        self.assertLess(usage.index("--dry-run"), usage.index("<bootstrap>"))
        self.assertLess(usage.index("--dest"), usage.index("<bootstrap>"))
        self.assertLess(usage.index("<bootstrap>"), usage.index("--name"))

    def test_the_line_of_the_usage_typed_back_is_accepted(self) -> None:
        dest = make_tmp(self) / "out"

        code, out, err = run(
            [
                "build",
                "--dry-run",
                "--dest",
                str(dest),
                ENTITY,
                "--name",
                "order",
            ]
        )

        self.assertEqual((code, err), (0, ""))
        self.assertIn("order.py", out.splitlines())

    def test_a_percent_in_a_help_or_a_pattern_is_shown(self) -> None:
        bootstrap = write_bootstrap(
            self,
            {"a.txt.tmpl": "@X@"},
            'x = Param("1", pattern=r"[0-9%]+", cli_help="100% of it")',
        )

        _, out, _ = run_exit(["build", str(bootstrap), "--help"])

        self.assertIn("100% of it", out)
        self.assertIn("[0-9%]+", out)

    def test_an_empty_value_reaches_the_plan(self) -> None:
        dest = make_tmp(self) / "out"
        bootstrap = write_bootstrap(
            self, {"a.txt.tmpl": "[@X@]"}, 'x = Param("dflt")'
        )

        code, _, _ = run(
            ["build", "--dest", str(dest), str(bootstrap), "--x", ""]
        )

        self.assertEqual(code, 0)
        self.assertEqual((dest / "a.txt").read_text(), "[]")
