import argparse
import contextlib
import io
import json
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
    format_listing,
    get_option_name,
    main,
    read_params,
    regexp_validator,
)
from py_bootstrap.discovery import Listed
from py_bootstrap.params import NameParams, Param, Params
from tests.helpers import (
    FIXTURES,
    forbid_entry_points,
    isolate_git,
    isolate_logging,
    make_domain_package,
    make_pathless_domain,
    make_tmp,
    patch_entry_points,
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


LISTED = [
    Listed("ingots/entity", "An entity of the ingots.", None),
    Listed("ingots/old", "", "no Params class in ingots.old"),
    Listed("x/y", "Short", None),
]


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


class FormatListingTestCase(unittest.TestCase):
    def test_a_line_per_entry_with_the_ids_padded_to_the_longest(self) -> None:
        text = format_listing(LISTED, "text")

        self.assertEqual(
            text,
            "ingots/entity  An entity of the ingots.\n"
            "ingots/old     BROKEN: no Params class in ingots.old\n"
            "x/y            Short",
        )

    def test_there_is_no_trailing_newline(self) -> None:
        self.assertFalse(format_listing(LISTED, "text").endswith("\n"))
        self.assertFalse(format_listing(LISTED, "json").endswith("\n"))

    def test_one_entry_has_the_id_two_spaces_and_the_description(self) -> None:
        text = format_listing([Listed("a/b", "Thing", None)], "text")

        self.assertEqual(text, "a/b  Thing")

    def test_a_broken_entry_has_the_reason_in_place_of_the_description(
        self,
    ) -> None:
        text = format_listing([Listed("ingots", "", "cannot import")], "text")

        self.assertEqual(text, "ingots  BROKEN: cannot import")

    def test_the_padding_follows_a_broken_entry_too(self) -> None:
        text = format_listing(
            [Listed("a", "", "why"), Listed("a/long", "D", None)], "text"
        )

        self.assertEqual(text, "a       BROKEN: why\na/long  D")

    def test_the_first_line_of_a_description_is_stripped_again(self) -> None:
        text = format_listing([Listed("a/b", "Title   \nmore", None)], "text")

        self.assertEqual(text, "a/b  Title")

    def test_the_first_line_of_a_reason_is_stripped_again(self) -> None:
        text = format_listing([Listed("a", "", "x  \ny")], "text")

        self.assertEqual(text, "a  BROKEN: x")

    def test_a_non_ascii_description_is_written_as_it_is(self) -> None:
        text = format_listing([Listed("a/b", "Caf\u00e9 \u2713", None)], "text")

        self.assertEqual(text, "a/b  Caf\u00e9 \u2713")

    def test_json_keeps_non_ascii_text_raw(self) -> None:
        text = format_listing([Listed("a/b", "Caf\u00e9 \u2713", None)], "json")

        self.assertIn("Caf\u00e9 \u2713", text)
        self.assertNotIn("\\u00e9", text)

    def test_a_description_is_cut_to_its_first_line_in_text(self) -> None:
        cases = {
            "First\nsecond": "a/b  First",
            "\nsecond": "a/b  second",
            "  x  \n": "a/b  x",
        }
        for description, expected in cases.items():
            with self.subTest(description=description):
                text = format_listing(
                    [Listed("a/b", description, None)], "text"
                )

                self.assertEqual(text, expected)

    def test_an_empty_description_is_the_bare_id_without_padding(self) -> None:
        for description in ("", "   \n"):
            with self.subTest(description=description):
                text = format_listing(
                    [
                        Listed("a/b", description, None),
                        Listed("a/longer", "D", None),
                    ],
                    "text",
                )

                self.assertEqual(text, "a/b\na/longer  D")

    def test_a_reason_is_cut_to_its_first_line_in_text_and_whole_in_json(
        self,
    ) -> None:
        entry = Listed("a/b", "", "cannot import a.b: boom\nline two")

        self.assertEqual(
            format_listing([entry], "text"),
            "a/b  BROKEN: cannot import a.b: boom",
        )
        self.assertEqual(
            json.loads(format_listing([entry], "json"))[0]["reason"],
            "cannot import a.b: boom\nline two",
        )

    def test_no_entry_is_an_empty_text(self) -> None:
        self.assertEqual(format_listing([], "text"), "")

    def test_the_order_of_the_entries_is_kept(self) -> None:
        text = format_listing(
            [Listed("b/x", "B", None), Listed("a/x", "A", None)], "text"
        )

        self.assertEqual(text, "b/x  B\na/x  A")

    def test_json_is_a_list_of_id_description_and_reason(self) -> None:
        text = format_listing(LISTED, "json")

        self.assertEqual(
            json.loads(text),
            [
                {
                    "id": "ingots/entity",
                    "description": "An entity of the ingots.",
                    "reason": None,
                },
                {
                    "id": "ingots/old",
                    "description": "",
                    "reason": "no Params class in ingots.old",
                },
                {"id": "x/y", "description": "Short", "reason": None},
            ],
        )

    def test_json_is_indented_by_two_with_null_for_no_reason(self) -> None:
        text = format_listing([Listed("a/b", "Thing", None)], "json")

        self.assertEqual(
            text,
            "[\n"
            "  {\n"
            '    "id": "a/b",\n'
            '    "description": "Thing",\n'
            '    "reason": null\n'
            "  }\n"
            "]",
        )

    def test_json_keeps_the_order_of_the_entries(self) -> None:
        text = format_listing(
            [Listed("b/x", "B", None), Listed("a/x", "A", None)], "json"
        )

        self.assertEqual([e["id"] for e in json.loads(text)], ["b/x", "a/x"])

    def test_json_of_no_entry_is_an_empty_list(self) -> None:
        self.assertEqual(format_listing([], "json"), "[]")

    def test_a_description_with_quotes_survives_json(self) -> None:
        text = format_listing([Listed("a/b", 'say "hi"\n', None)], "json")

        self.assertEqual(json.loads(text)[0]["description"], 'say "hi"\n')


GOOD_AND_OTHER = [("good", "tstdom_good"), ("other", "tstdom_other")]


class MainListTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)

    def test_the_text_is_on_stdout_with_a_newline(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        code, out, err = run(["list"])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue(out.endswith("\n"))
        self.assertFalse(out.endswith("\n\n"))
        lines = out.splitlines()
        self.assertEqual(len(lines), 5)
        self.assertEqual(
            lines[0],
            "good/broken    BROKEN: "
            "cannot import tstdom_good.broken: RuntimeError: boom",
        )
        self.assertEqual(lines[1], "good/entity    Entity of a domain")
        self.assertEqual(
            lines[2],
            "good/noparams  BROKEN: no Params class in tstdom_good.noparams",
        )
        self.assertEqual(lines[3], "good/other     A bootstrap with no params")
        self.assertEqual(lines[4], "other/thing    A thing")

    def test_json_is_on_stdout_with_a_newline(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        code, out, err = run(["list", "--output", "json"])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue(out.endswith("]\n"))
        self.assertFalse(out.endswith("\n\n"))
        data = json.loads(out)
        self.assertEqual(
            [e["id"] for e in data],
            [
                "good/broken",
                "good/entity",
                "good/noparams",
                "good/other",
                "other/thing",
            ],
        )
        by_id = {e["id"]: e for e in data}
        self.assertEqual(
            by_id["good/entity"],
            {
                "id": "good/entity",
                "description": "Entity of a domain",
                "reason": None,
            },
        )
        self.assertEqual(by_id["good/broken"]["description"], "")
        self.assertEqual(
            by_id["good/broken"]["reason"],
            "cannot import tstdom_good.broken: RuntimeError: boom",
        )
        self.assertEqual(
            out, json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        )

    def test_it_exits_zero_whatever_is_broken(self) -> None:
        use_domains(
            self,
            [
                ("explodes", "tstdom_explodes"),
                ("good", "tstdom_good"),
                ("x", "json.decoder"),
                ("dup", "tstdom_other"),
                ("dup", "tstdom_empty"),
            ],
        )

        for argv in (["list"], ["list", "--output", "json"]):
            with self.subTest(argv=argv):
                code, out, _ = run(argv)

                self.assertEqual(code, 0)
                self.assertIn("explodes", out)
                self.assertIn("good/entity", out)

    def test_no_domain_prints_nothing_in_text(self) -> None:
        use_domains(self, [])

        code, out, err = run(["list"])

        self.assertEqual((code, out, err), (0, "", ""))

    def test_a_domain_with_no_bootstrap_prints_nothing_in_text(self) -> None:
        use_domains(self, [("empty", "tstdom_empty")])

        self.assertEqual(run(["list"]), (0, "", ""))

    def test_no_domain_prints_an_empty_list_in_json(self) -> None:
        use_domains(self, [])

        code, out, err = run(["list", "--output", "json"])

        self.assertEqual((code, out, err), (0, "[]\n", ""))

    def test_the_verbosity_option_goes_before_the_command(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        code, out, _ = run(["-v", "list"])

        self.assertEqual(code, 0)
        self.assertIn("good/entity", out)

    def test_info_logs_a_line_per_domain_imported_to_stderr(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        code, out, err = run(["-v", "list"])

        self.assertEqual(code, 0)
        lines = err.splitlines()
        for line in lines:
            self.assertTrue(line.startswith("INFO: "), line)
        self.assertEqual(len([x for x in lines if "good" in x]), 1, err)
        self.assertEqual(len([x for x in lines if "other" in x]), 1, err)
        self.assertNotIn("INFO", out)

    def test_a_domain_that_fails_has_one_info_line_too(self) -> None:
        use_domains(
            self,
            [
                ("explodes", "tstdom_explodes"),
                ("dup", "tstdom_good"),
                ("dup", "tstdom_other"),
            ],
        )

        code, _, err = run(["-v", "list"])

        self.assertEqual(code, 0)
        lines = err.splitlines()
        for name in ("explodes", "dup"):
            with self.subTest(domain=name):
                self.assertEqual(len([x for x in lines if name in x]), 1, err)

    def test_a_quiet_run_prints_nothing_to_stderr(self) -> None:
        use_domains(self, GOOD_AND_OTHER)

        self.assertEqual(run(["list"])[2], "")
        self.assertEqual(run(["list", "--output", "json"])[2], "")

    def test_stdout_of_json_has_no_log_lines_with_verbosity(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        code, out, err = run(["-v", "list", "--output", "json"])

        self.assertEqual(code, 0)
        json.loads(out)
        self.assertIn("INFO: ", err)


class MainListPluginsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)

    def test_a_domain_with_no_path_is_listed_as_broken(self) -> None:
        make_pathless_domain(self, "tstdom_nopath")
        patch_entry_points(self, [("dom", "tstdom_nopath")])

        code, out, err = run(["list"])

        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "dom  BROKEN: the domain package is not a directory: "
            "tstdom_nopath\n",
        )

    def test_argparse_exits_of_phase_two_are_not_swallowed(self) -> None:
        use_domains(self, [("exitdom", "tstdom_exits")])
        dest = str(make_tmp(self) / "out")

        for argv, expected in (
            (["build", ENTITY, "--help"], 0),
            (["build", "--dest", dest, ENTITY, "--name", "../x"], 2),
        ):
            with self.subTest(argv=argv):
                code, _, _ = run_exit(argv)

                self.assertEqual(code, expected)

    def test_a_keyboard_interrupt_at_import_is_not_caught(self) -> None:
        make_domain_package(
            self, "tstdom_stop", {"stop": "raise KeyboardInterrupt\n"}
        )
        use_domains(self, [("stop", "tstdom_stop")])

        with self.assertRaises(KeyboardInterrupt):
            run(["list"])


class MainBuildPluginExitTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)

    def test_a_domain_that_exits_at_import_is_an_error_and_not_an_exit(
        self,
    ) -> None:
        use_domains(self, [("exitdom", "tstdom_exits")])

        code, out, err = run(["build", "exitdom/anything"])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("SystemExit: 3", err)

    def test_a_bootstrap_of_a_domain_that_exits_at_import_is_an_error(
        self,
    ) -> None:
        make_domain_package(
            self, "tstdom_leaves", {"leaves": "import sys\nsys.exit(3)\n"}
        )
        use_domains(self, [("leaves", "tstdom_leaves")])

        code, out, err = run(["build", "leaves/leaves"])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("SystemExit: 3", err)

    def test_a_bootstrap_by_path_that_exits_at_import_is_an_error(self) -> None:
        code, out, err = run(["build", str(FIXTURES / "broken_exits")])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("SystemExit: 3", err)

    def test_a_keyboard_interrupt_at_import_is_not_caught(self) -> None:
        with self.assertRaises(KeyboardInterrupt):
            run(["build", str(FIXTURES / "broken_interrupt")])
