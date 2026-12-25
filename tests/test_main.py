import contextlib
import io
import json
import logging
import os
import runpy
import sys
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

import py_bootstrap
from py_bootstrap.__main__ import main
from py_bootstrap.params import NameParams
from tests.helpers import (
    FIXTURES,
    chdir,
    forbid_entry_points,
    isolate_git,
    isolate_logging,
    make_domain_package,
    make_pathless_domain,
    make_tmp,
    patch_entry_points,
    purge_path_modules,
    run,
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


GOOD_AND_OTHER = [("good", "tstdom_good"), ("other", "tstdom_other")]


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

    def steps_bootstrap(self, text: str, includes: str = "") -> Path:
        return write_bootstrap(
            self,
            {"a.txt.tmpl": "@NAME@"},
            "name = Param()",
            header=f"NEXT_STEPS = {text!r}\n{includes}",
        )

    def test_a_build_prints_the_next_steps_after_the_files(self) -> None:
        root = self.steps_bootstrap("Wire @NAME@\nby hand.")

        code, out, err = run(
            ["build", "--dest", str(self.dest), str(root), "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, "next steps:\n  Wire order\n  by hand.\n")
        self.assertEqual((self.dest / "a.txt").read_text(), "order")

    def test_the_next_steps_of_the_includes_follow_a_blank_line(self) -> None:
        root = self.steps_bootstrap("Own.", 'INCLUDES = ["../inc"]')
        write_files(
            root.parent / "inc",
            {
                "__init__.py": (
                    "from py_bootstrap.params import Params\n\n"
                    'DESCRIPTION = "Inc"\nNEXT_STEPS = "Inc for @NAME@."\n\n\n'
                    "class Params(Params): ...\n"
                ),
                "i.txt": "i",
            },
        )

        code, out, _ = run(
            ["build", "--dest", str(self.dest), str(root), "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out, "next steps:\n  Own.\n\n  Inc for order.\n")

    def test_a_dry_run_prints_no_next_steps(self) -> None:
        root = self.steps_bootstrap("Wire @NAME@.")

        code, out, _ = run(
            [
                "build",
                "--dry-run",
                "--dest",
                str(self.dest),
                str(root),
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out, "a.txt\n")

    def test_a_forced_build_prints_the_next_steps_again(self) -> None:
        root = self.steps_bootstrap("Wire @NAME@.")
        argv = ["build", "--dest", str(self.dest), str(root), "--name", "o"]
        run(argv)

        code, out, _ = run(["build", "--force", *argv[1:]])

        self.assertEqual(code, 0)
        self.assertEqual(out, "next steps:\n  Wire o.\n")

    def test_a_build_with_no_next_steps_prints_nothing(self) -> None:
        code, out, _ = run(
            ["build", "--dest", str(self.dest), ENTITY, "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_a_bad_text_fails_before_anything_is_written(self) -> None:
        root = self.steps_bootstrap("Wire @NOBODY@.")

        code, out, err = run(
            ["build", "--dest", str(self.dest), str(root), "--name", "order"]
        )

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("NEXT_STEPS", err)
        self.assertFalse(self.dest.exists())

    def test_describe_shows_the_next_steps_as_written(self) -> None:
        root = self.steps_bootstrap("Wire @NAME@.")

        code, out, _ = run(["describe", str(root)])

        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("\nnext steps:\n  Wire @NAME@.\n"), out)

    def deprecated_bootstrap(self, header: str = "") -> Path:
        return write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@ @NAME@"},
            "name = Param()\nold = Param('x', deprecated='use @NAME@')\n"
            "zed = Param('z', deprecated='use @NAME@')",
            header=header,
        )

    def test_a_build_logs_the_deprecated_warning_and_prints_no_block(
        self,
    ) -> None:
        root = self.deprecated_bootstrap('NEXT_STEPS = "Wire @NAME@."')

        code, out, err = run(
            ["build", "--dest", str(self.dest), str(root), "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "a.txt").read_text(), "x order")
        self.assertIn("WARNING: @OLD@ is deprecated: use @NAME@", err)
        self.assertNotIn("deprecated", out)
        self.assertEqual(out, "next steps:\n  Wire order.\n")

    def test_a_dry_run_logs_the_warning_and_prints_only_the_paths(self) -> None:
        root = self.deprecated_bootstrap()

        code, out, err = run(
            [
                "build",
                "--dry-run",
                "--dest",
                str(self.dest),
                str(root),
                "--name",
                "order",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out, "a.txt\n")
        self.assertIn("WARNING: @OLD@ is deprecated: use @NAME@", err)
        self.assertFalse(self.dest.exists())

    def test_a_deprecated_value_of_an_include_is_logged_not_printed(
        self,
    ) -> None:
        purge_path_modules(self)

        code, out, err = run(
            [
                "build",
                "--dest",
                str(self.dest),
                str(FIXTURES / "deprecated_includer"),
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual((self.dest / "old.txt").read_text(), "legacy\n")
        self.assertIn("WARNING: @OLD@ is deprecated: use @NEW@", err)
        self.assertNotIn("deprecated", out)

    def test_a_build_naming_no_deprecated_value_logs_no_warning(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@NAME@"},
            "name = Param()\nold = Param('x', deprecated='use @NAME@')",
        )

        code, out, err = run(
            ["build", "--dest", str(self.dest), str(root), "--name", "order"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertNotIn("deprecated", err)

    def test_an_unused_deprecated_param_cannot_be_given(self) -> None:
        root = self.deprecated_bootstrap()

        code, out, err = run_exit(
            [
                "build",
                "--dest",
                str(self.dest),
                str(root),
                "--name",
                "order",
                "--zed",
                "v",
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("--zed", err)
        self.assertFalse(self.dest.exists())

    def test_describe_marks_a_deprecated_param_in_json_and_text(self) -> None:
        root = self.deprecated_bootstrap()

        _, as_json, _ = run(["describe", "--output", "json", str(root)])
        _, as_text, _ = run(["describe", str(root)])

        entries = {
            entry["name"]: entry
            for entry in json.loads(as_json)["required"]
            + json.loads(as_json)["optional"]
        }
        self.assertEqual(entries["old"]["deprecated"], "use @NAME@")
        self.assertIsNone(entries["name"]["deprecated"])
        self.assertIn("(deprecated: use @NAME@)", as_text)
        self.assertNotIn("--zed", as_text)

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
        self.assertEqual(len(lines), 6)
        self.assertEqual(
            lines[0],
            "good/Camel     BROKEN: the name 'Camel' is not valid: "
            "a lowercase letter, then letters, digits or underscores",
        )
        self.assertEqual(
            lines[1],
            "good/broken    BROKEN: "
            "cannot import tstdom_good.broken: RuntimeError: boom",
        )
        self.assertEqual(lines[2], "good/entity    Entity of a domain")
        self.assertEqual(
            lines[3],
            "good/noparams  BROKEN: no Params class in tstdom_good.noparams",
        )
        self.assertEqual(lines[4], "good/other     A bootstrap with no params")
        self.assertEqual(lines[5], "other/thing    A thing")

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
                "good/Camel",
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


class MainDescribeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)

    def test_the_text_is_on_stdout_with_a_newline(self) -> None:
        code, out, err = run(["describe", ENTITY])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(
            out,
            "entity\n"
            "Entity of an ingot\n"
            "\n"
            "required:\n"
            "  --name  kebab or snake case "
            "(pattern: [a-z][a-z0-9]*([-_][a-z0-9]+)*)\n"
            "\n"
            "files:\n"
            "  .gitignore\n"
            "  @PYTHON_NAME@.py\n"
            "  README.md\n"
            "  docs/notes.txt\n",
        )

    def test_json_is_the_dict_of_the_python_api(self) -> None:
        code, out, err = run(["describe", "--output", "json", ENTITY])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertTrue(out.endswith("}\n"))
        self.assertEqual(json.loads(out), py_bootstrap.describe(ENTITY))
        self.assertEqual(
            out,
            json.dumps(
                py_bootstrap.describe(ENTITY), indent=2, ensure_ascii=False
            )
            + "\n",
        )
        self.assertEqual(
            list(json.loads(out)),
            [
                "id",
                "description",
                "required",
                "optional",
                "files",
                "next_steps",
            ],
        )

    def test_a_bootstrap_of_a_domain_is_described_by_its_id(self) -> None:
        use_domains(self, GOOD_AND_OTHER)

        code, out, err = run(["describe", "--output", "json", "good/entity"])

        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["id"], "good/entity")
        self.assertEqual(data["description"], "Entity of a domain")
        self.assertEqual(data["files"], ["@PYTHON_NAME@.py"])
        self.assertEqual(data, py_bootstrap.describe("good/entity"))

    def test_the_keys_of_the_entries_are_in_the_documented_order(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@REQ@ @OPT@\n"},
            "req = Param()\nopt = Param('v')",
        )

        code, out, _ = run(["describe", "--output", "json", str(root)])

        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(
            list(data["required"][0]),
            ["name", "pattern", "cli_help", "reason", "deprecated"],
        )
        self.assertEqual(
            list(data["optional"][0]),
            [
                "name",
                "pattern",
                "cli_help",
                "default",
                "default_from",
                "deprecated",
            ],
        )

    def test_the_output_option_may_follow_the_reference_or_not(self) -> None:
        code, out, _ = run(["describe", ENTITY, "--output", "json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["id"], "entity")

    def test_a_description_of_a_bootstrap_with_nothing_to_show(self) -> None:
        root = write_bootstrap(self, {}, description="Just words")

        code, out, _ = run(["describe", str(root)])

        self.assertEqual((code, out), (0, "bootstrap\nJust words\n"))

    def test_a_derived_default_is_null_in_json(self) -> None:
        isolate_git(self, GIT)
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@AUTHOR@\n"},
            "from py_bootstrap.params import git_config\n"
            "author = Param(git_config('user.name'), cli_help='from git')",
        )

        code, out, err = run(["describe", "--output", "json", str(root)])

        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["required"], [])
        self.assertIsNone(data["optional"][0]["default"])

    def test_a_param_without_git_config_is_required(self) -> None:
        isolate_git(self, None)
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@AUTHOR@\n"},
            "from py_bootstrap.params import git_config\n"
            "author = Param(git_config('user.name'), cli_help='from git')",
        )

        code, out, _ = run(["describe", "--output", "json", str(root)])

        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual([p["name"] for p in data["required"]], ["author"])
        self.assertEqual(data["optional"], [])

    def test_describe_runs_no_work_of_the_parser_of_build(self) -> None:
        with mock.patch(
            "py_bootstrap.cli.building.describe",
            side_effect=AssertionError("build's parser must not probe"),
        ):
            code, out, err = run(["describe", ENTITY])

        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("entity\n"))

    def test_nothing_is_written(self) -> None:
        cwd = make_tmp(self)
        chdir(self, cwd)
        before = sorted(
            p
            for p in FIXTURES.joinpath("entity").rglob("*")
            if "__pycache__" not in p.parts
        )

        code, _, _ = run(["describe", ENTITY])

        self.assertEqual(code, 0)
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(
            before,
            sorted(
                p
                for p in FIXTURES.joinpath("entity").rglob("*")
                if "__pycache__" not in p.parts
            ),
        )

    def test_it_is_in_the_help_of_the_tool(self) -> None:
        code, out, _ = run_exit(["--help"])

        self.assertEqual(code, 0)
        self.assertIn("describe", out)

    def test_the_help_of_describe_shows_the_output_option(self) -> None:
        code, out, _ = run_exit(["describe", ENTITY, "--help"])

        self.assertEqual(code, 0)
        self.assertIn("--output", out)

    def test_an_unknown_id_is_an_error_on_stderr_alone(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        code, out, err = run(["describe", "good/nothing"])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("good/nothing", err)

    def test_a_broken_bootstrap_is_an_error_on_stderr_alone(self) -> None:
        for output in ("text", "json"):
            with self.subTest(output=output):
                code, out, err = run(
                    [
                        "describe",
                        "--output",
                        output,
                        str(FIXTURES / "broken_raises"),
                    ]
                )

                self.assertEqual((code, out), (1, ""))
                self.assertIn("boom", err)

    def test_an_undeclared_placeholder_is_an_error_with_its_place(self) -> None:
        code, out, err = run(["describe", str(FIXTURES / "typo")])

        self.assertEqual(code, 1)
        self.assertEqual(
            err, "a.txt.tmpl:2: unknown placeholder @CLASS_NAEM@\n"
        )
        self.assertEqual(out, "")

    def test_an_unknown_output_is_a_usage_error(self) -> None:
        code, out, err = run_exit(["describe", "--output", "xml", ENTITY])

        self.assertEqual((code, out), (2, ""))
        self.assertIn("--output", err)

    def test_no_reference_is_a_usage_error(self) -> None:
        code, out, _ = run_exit(["describe"])

        self.assertEqual((code, out), (2, ""))

    def test_a_param_is_a_usage_error(self) -> None:
        code, out, _ = run_exit(["describe", ENTITY, "--name", "x"])

        self.assertEqual((code, out), (2, ""))

    def test_info_logs_the_bootstrap_to_stderr_not_stdout(self) -> None:
        code, out, err = run(["-v", "describe", "--output", "json", ENTITY])

        self.assertEqual(code, 0)
        json.loads(out)
        self.assertIn("entity", err)
        self.assertTrue(err.startswith("INFO: "), err)


class ModuleEntryTestCase(unittest.TestCase):
    def test_python_dash_m_runs_main_and_exits_with_its_code(self) -> None:
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["bootstrap", "--help"]):
            with mock.patch.dict(sys.modules):
                # run_module warns when the module is already imported
                sys.modules.pop("py_bootstrap.__main__")
                with contextlib.redirect_stdout(out):
                    with self.assertRaises(SystemExit) as caught:
                        runpy.run_module("py_bootstrap", run_name="__main__")

        self.assertEqual(caught.exception.code, 0)
        self.assertIn("usage: bootstrap", out.getvalue())


EXPORT_NAMES = [
    "@NAME@.py.tmpl",
    "__init__.py",
    "a.txt",
    "a/c.txt",
    "docs/a.txt",
    "dot-x",
]
"""The files of the exported bootstrap in the order of their `as_posix()`
text: `a.txt` before `a/c.txt`, as `Path` would not sort them."""


class MainExportTestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        self.root = write_bootstrap(
            self,
            {
                "@NAME@.py.tmpl": "class @NAME@: ...\n",
                "dot-x": "x\n",
                "docs/a.txt": "a\n",
                "a.txt": "a\n",
                "a/c.txt": "c\n",
            },
            "name = Param()",
        )
        self.dest = make_tmp(self) / "out"

    def test_an_export_prints_the_absolute_paths_sorted(self) -> None:
        code, out, err = run(
            ["export", "--dest", str(self.dest), str(self.root)]
        )

        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines, [str(self.dest / n) for n in EXPORT_NAMES])
        self.assertTrue(all(Path(line).is_file() for line in lines))
        self.assertEqual(
            (self.dest / "@NAME@.py.tmpl").read_text(), "class @NAME@: ...\n"
        )

    def test_a_bootstrap_of_a_domain_goes_to_the_name_after_the_slash(
        self,
    ) -> None:
        use_domains(self, GOOD_AND_OTHER)
        cwd = make_tmp(self)
        chdir(self, cwd)

        code, out, err = run(["export", "good/entity"])

        self.assertEqual((code, err), (0, ""))
        self.assertIn(str(cwd / "entity" / "__init__.py"), out.splitlines())

    def test_a_dry_run_prints_the_paths_and_writes_nothing(self) -> None:
        code, out, err = run(
            ["export", "--dry-run", "--dest", str(self.dest), str(self.root)]
        )

        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out.splitlines(), [str(self.dest / n) for n in EXPORT_NAMES]
        )
        self.assertFalse(self.dest.exists())

    def test_a_conflict_is_all_the_paths_on_stderr_and_exit_1(self) -> None:
        write_files(self.dest, {"dot-x": "mine", "docs/a.txt": "mine"})

        code, out, err = run(
            ["export", "--dest", str(self.dest), str(self.root)]
        )

        self.assertEqual((code, out), (1, ""))
        self.assertIn("dot-x", err)
        self.assertIn("a.txt", err)
        self.assertFalse((self.dest / "__init__.py").exists())
        self.assertEqual((self.dest / "dot-x").read_text(), "mine")

    def test_an_unknown_id_is_a_message_on_stderr_and_exit_1(self) -> None:
        use_domains(self, GOOD_AND_OTHER)
        chdir(self, make_tmp(self))

        code, out, err = run(["export", "good/nothing"])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("good/nothing", err)

    def test_a_broken_bootstrap_is_a_message_on_stderr_and_exit_1(self) -> None:
        root = make_tmp(self) / "broken"
        write_files(root, {"__init__.py": "raise RuntimeError('boom')\n"})

        code, out, err = run(["export", "--dest", str(self.dest), str(root)])

        self.assertEqual((code, out), (1, ""))
        self.assertNotEqual(err, "")
        self.assertFalse(self.dest.exists())

    def test_an_extra_positional_is_a_usage_error(self) -> None:
        code, out, err = run_exit(
            ["export", "--dest", str(self.dest), str(self.root), "extra"]
        )

        self.assertEqual((code, out), (2, ""))
        self.assertIn("extra", err)
        self.assertFalse(self.dest.exists())

    def test_a_param_of_the_bootstrap_is_a_usage_error(self) -> None:
        code, _, _ = run_exit(
            ["export", "--dest", str(self.dest), str(self.root), "--name", "x"]
        )

        self.assertEqual(code, 2)
        self.assertFalse(self.dest.exists())

    def test_the_help_works_without_a_reference(self) -> None:
        code, out, _ = run_exit(["export", "--help"])

        self.assertEqual(code, 0)
        for option in ("--dest", "--force", "--dry-run"):
            self.assertIn(option, out)

    def test_it_is_in_the_help_of_the_tool(self) -> None:
        code, out, _ = run_exit(["--help"])

        self.assertEqual(code, 0)
        self.assertIn("export", out)

    def test_verbosity_before_the_command_works(self) -> None:
        code, out, _ = run(
            ["-v", "export", "--dest", str(self.dest), str(self.root)]
        )

        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 6)

    def test_the_copy_builds_as_the_original_through_main(self) -> None:
        run(["export", "--dest", str(self.dest), str(self.root)])
        out_a, out_b = make_tmp(self) / "a", make_tmp(self) / "b"

        code_a, _, _ = run(
            ["build", "--dest", str(out_a), str(self.root), "--name", "fish"]
        )
        code_b, _, _ = run(
            ["build", "--dest", str(out_b), str(self.dest), "--name", "fish"]
        )

        self.assertEqual((code_a, code_b), (0, 0))
        files_a = {
            p.relative_to(out_a): p.read_bytes()
            for p in out_a.rglob("*")
            if p.is_file()
        }
        files_b = {
            p.relative_to(out_b): p.read_bytes()
            for p in out_b.rglob("*")
            if p.is_file()
        }
        self.assertEqual(files_a, files_b)
        self.assertEqual(
            sorted(str(p) for p in files_b),
            [".x", "a.txt", "a/c.txt", "docs/a.txt", "fish.py"],
        )

    def test_skip_existing_is_a_usage_error(self) -> None:
        code, out, err = run_exit(
            [
                "export",
                "--skip-existing",
                "--dest",
                str(self.dest),
                str(self.root),
            ]
        )

        self.assertEqual((code, out), (2, ""))
        self.assertIn("--skip-existing", err)
        self.assertFalse(self.dest.exists())

    def test_a_dest_inside_the_bootstrap_is_an_error_and_writes_nothing(
        self,
    ) -> None:
        code, out, err = run(
            ["export", "--dest", str(self.root / "copy"), str(self.root)]
        )

        self.assertEqual((code, out), (1, ""))
        self.assertNotEqual(err, "")
        self.assertFalse((self.root / "copy").exists())


class NonStrValueTestCase(unittest.TestCase):
    """A derived value that is no `str` is the usual error of `main`, one
    line and no traceback, for every command that reads the params."""

    def setUp(self) -> None:
        isolate_logging(self)
        self.dest = make_tmp(self) / "out"

    def targets(self) -> dict[str, str]:
        computed = write_bootstrap(
            self,
            {"a.txt.tmpl": "n=@COUNT@"},
            "@computed\ndef count(self) -> str:\n    return 3\n",
            name="cint",
        )
        default = write_bootstrap(
            self,
            {"a.txt.tmpl": "n=@COUNT@"},
            "count = Param(lambda p: 3)",
            name="cdef",
        )
        return {"computed": str(computed), "default": str(default)}

    def test_each_command_gives_the_usual_error(self) -> None:
        commands = {
            "build": lambda ref: ["build", "--dest", str(self.dest), ref],
            "describe": lambda ref: ["describe", ref],
        }
        for kind, ref in self.targets().items():
            for command, argv in commands.items():
                with self.subTest(kind=kind, command=command):
                    code, out, err = run(argv(ref))

                    self.assertEqual((code, out), (1, ""))
                    self.assertIn("count", err)
                    self.assertIn("int", err)
                    self.assertNotIn("Traceback", err)
                    self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertFalse(self.dest.exists())
