"""`py_bootstrap.testing`: the contract of a bootstrap, for its author."""

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from py_bootstrap import errors, testing
from py_bootstrap.discovery import load
from tests.helpers import (
    FIXTURES,
    chdir,
    isolate_logging,
    make_domain_tree,
    make_tmp,
    patch_entry_points,
    purge_path_modules,
    use_domains,
    write_bootstrap,
    write_files,
)

ENTITY = str(FIXTURES / "entity")
HEAD = "from py_bootstrap.params import Param, Params as _Base, computed\n\n"


def source(body: str = "...") -> str:
    """The `__init__.py` of a bootstrap whose `Params` has `body`."""
    indented = "\n".join("    " + line for line in body.splitlines())
    return (
        f'{HEAD}DESCRIPTION = "A test"\n\n\nclass Params(_Base):\n{indented}\n'
    )


def includes_source(includes: list[str], body: str = "...") -> str:
    """Like `source`, with `INCLUDES`."""
    return source(body).replace(
        "DESCRIPTION", f"INCLUDES = {includes!r}\nDESCRIPTION", 1
    )


class TestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_logging(self)
        purge_path_modules(self)

    def tree(self, files: dict[str, str | bytes]) -> Path:
        """Bootstraps by path side by side in a temporary directory."""
        return write_files(make_tmp(self), files)

    def required(self) -> Path:
        """A bootstrap with the required param `widget_label`."""
        return write_bootstrap(
            self,
            {"a.txt.tmpl": "@WIDGET_LABEL@"},
            'widget_label = Param(pattern=r"[a-z]+")',
        )

    def sandbox(self) -> tuple[Path, Path]:
        """An empty current directory and an empty temporary one (the
        system's, for the test): what the checks must leave empty."""
        cwd = make_tmp(self)
        tmp = make_tmp(self)
        chdir(self, cwd)
        self.enterContext(mock.patch.object(tempfile, "tempdir", str(tmp)))
        return cwd, tmp


class CheckBootstrapTestCase(TestCase):
    def test_a_good_bootstrap_has_no_problem(self) -> None:
        bootstrap = load(ENTITY)

        self.assertEqual(testing.check_bootstrap(bootstrap, {"name": "x"}), ())

    def test_a_good_bootstrap_with_no_required_param_needs_no_params(
        self,
    ) -> None:
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@GREETING@"}, 'greeting = Param("hi")'
        )

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_a_placeholder_that_is_not_declared_is_a_problem_naming_it(
        self,
    ) -> None:
        bootstrap = load(FIXTURES / "typo")

        problems = testing.check_bootstrap(bootstrap, {"name": "x"})

        self.assertTrue(any("CLASS_NAEM" in line for line in problems))
        self.assertTrue(all(isinstance(line, str) for line in problems))

    def test_a_placeholder_in_a_path_that_is_not_declared_is_a_problem(
        self,
    ) -> None:
        root = write_bootstrap(self, {"@WHERE_TO@/a.txt.tmpl": "a"})

        problems = testing.check_bootstrap(load(root))

        self.assertTrue(any("WHERE_TO" in line for line in problems))

    def test_an_own_param_that_no_file_uses_is_a_problem_naming_it(
        self,
    ) -> None:
        root = write_bootstrap(
            self, {"a.txt": "plain"}, 'lonely_param = Param("x")'
        )

        problems = testing.check_bootstrap(load(root))

        self.assertTrue(any("lonely_param" in line for line in problems))

    def test_an_own_param_used_only_through_a_computed_is_used(self) -> None:
        body = """
        base = Param("x")

        @computed
        def derived(self) -> str:
            return self.base * 2
        """
        root = write_bootstrap(self, {"a.txt.tmpl": "@DERIVED@"}, body)

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_an_own_param_used_in_a_path_only_is_used(self) -> None:
        root = write_bootstrap(
            self, {"@WHERE@/a.txt": "a"}, 'where = Param("x")'
        )

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_an_inherited_param_that_no_file_uses_is_not_a_problem(
        self,
    ) -> None:
        # `entity` has `NameParams` and no file uses `title`
        bootstrap = load(ENTITY)

        problems = testing.check_bootstrap(bootstrap, {"name": "x"})

        self.assertFalse(any("title" in line for line in problems))
        self.assertEqual(problems, ())

    def test_a_param_used_only_by_a_file_of_an_include_is_used(self) -> None:
        # the includer declares what its include uses
        root = self.tree(
            {
                "app/__init__.py": includes_source(
                    ["../common"], 'extra = Param("x")'
                ),
                "app/own.txt": "own",
                "common/__init__.py": source(),
                "common/shared.txt.tmpl": "@EXTRA@",
            }
        )

        self.assertEqual(testing.check_bootstrap(load(root / "app")), ())

    def test_a_hidden_base_that_uses_a_param_of_the_includer_is_good(
        self,
    ) -> None:
        make_domain_tree(
            self,
            "tsttd_pkg",
            {
                "__init__.py": '__all__ = ["app"]\n',
                "app/__init__.py": includes_source(
                    ["tsttd/base"], 'project = Param("p")'
                ),
                "app/own.txt": "own",
                "base/__init__.py": source(),
                "base/readme.tmpl": "@PROJECT@",
            },
        )
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

        self.assertEqual(testing.check("tsttd/app"), ())

    def test_an_undeclared_placeholder_of_the_next_steps_is_a_problem(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            header='NEXT_STEPS = "Wire @NOBODY_DECLARES@."',
        )

        problems = testing.check_bootstrap(load(root))

        self.assertTrue(
            any("NOBODY_DECLARES" in line for line in problems), problems
        )

    def test_a_param_used_only_by_the_next_steps_is_no_problem(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            "who = Param('me')",
            header='NEXT_STEPS = "Wire @WHO@."',
        )

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_a_pattern_of_exclude_that_matches_no_file_is_a_problem(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a", "README.md": "r"},
            header='EXCLUDE = ["README.md", "READM.md"]',
        )

        problems = testing.check_bootstrap(load(root))

        self.assertEqual(
            problems, ("bootstrap: EXCLUDE 'READM.md' matches no file",)
        )

    def test_exclude_of_an_include_is_checked_with_its_id(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../common"]),
                "app/own.txt": "own",
                "common/__init__.py": source().replace(
                    "DESCRIPTION", "EXCLUDE = ['nope']\nDESCRIPTION", 1
                ),
                "common/shared.txt": "s",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        self.assertEqual(problems, ("common: EXCLUDE 'nope' matches no file",))

    def test_an_undeclared_placeholder_of_an_include_is_a_line_with_its_id(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../common"]),
                "app/own.txt": "own",
                "common/__init__.py": source(),
                "common/shared.txt.tmpl": "@NOBODY_DECLARES@",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        lines = [line for line in problems if "NOBODY_DECLARES" in line]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("common"), lines[0])

    def test_an_undeclared_placeholder_of_a_hidden_include_is_a_line(
        self,
    ) -> None:
        make_domain_tree(
            self,
            "tsttd_pkg",
            {
                "__init__.py": '__all__ = ["app"]\n',
                "app/__init__.py": includes_source(["tsttd/base"]),
                "app/own.txt": "own",
                "base/__init__.py": source(),
                "base/readme.tmpl": "@NOBODY_DECLARES@",
            },
        )
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

        problems = testing.check_bootstrap(load("tsttd/app"))

        lines = [line for line in problems if "NOBODY_DECLARES" in line]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("tsttd/base"), lines[0])

    def test_an_include_is_diagnosed_with_its_own_class(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../common"]),
                "app/own.txt": "own",
                "common/__init__.py": source('orphan = Param("x")'),
                "common/shared.txt": "shared",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        self.assertEqual(
            len([line for line in problems if "orphan" in line]), 1
        )
        (line,) = [line for line in problems if "orphan" in line]
        self.assertTrue(line.startswith("common"), line)

    def test_a_hidden_include_is_diagnosed_too(self) -> None:
        make_domain_tree(
            self,
            "tsttd_pkg",
            {
                "__init__.py": '__all__ = ["visible"]\n',
                "visible/__init__.py": includes_source(["tsttd/hidden"]),
                "visible/f.txt": "f",
                "hidden/__init__.py": source('orphan = Param("x")'),
                "hidden/g.txt": "g",
            },
        )
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

        problems = testing.check_bootstrap(load("tsttd/visible"))

        (line,) = [line for line in problems if "orphan" in line]
        self.assertTrue(line.startswith("tsttd/hidden"), line)

    def test_an_include_of_an_include_is_diagnosed(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../mid"]),
                "app/own.txt": "own",
                "mid/__init__.py": includes_source(["../leaf"]),
                "mid/m.txt": "m",
                "leaf/__init__.py": source('orphan = Param("x")'),
                "leaf/l.txt": "l",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        (line,) = [line for line in problems if "orphan" in line]
        self.assertTrue(line.startswith("leaf"), line)

    def test_a_diamond_is_reported_once_per_include(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../left", "../right"]),
                "app/own.txt": "own",
                "left/__init__.py": includes_source(["../base"]),
                "left/l.txt": "l",
                "right/__init__.py": includes_source(["../base"]),
                "right/r.txt": "r",
                "base/__init__.py": source('orphan = Param("x")'),
                "base/b.txt": "b",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        self.assertEqual(
            len([line for line in problems if "orphan" in line]), 1
        )

    def test_a_plain_default_against_its_pattern_is_a_problem_naming_the_param(
        self,
    ) -> None:
        # a value is given, so the build succeeds: only the default is wrong
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@VERSION_TAG@"},
            r'version_tag = Param("abc", pattern=r"\d+")',
        )

        problems = testing.check_bootstrap(load(root), {"version_tag": "12"})

        self.assertEqual(len(problems), 1)
        self.assertIn("version_tag", problems[0])

    def test_a_default_function_against_its_pattern_is_a_problem(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@BUILD_TAG@"},
            'build_tag = Param(lambda params: "abc", pattern=r"\\d+")',
        )

        problems = testing.check_bootstrap(load(root), {"build_tag": "12"})

        self.assertEqual(len(problems), 1)
        self.assertIn("build_tag", problems[0])

    def test_a_default_of_an_inherited_param_that_no_file_uses_is_checked(
        self,
    ) -> None:
        # no file uses it, so the build and `diagnose` are silent about it
        root = self.tree(
            {
                "app/__init__.py": (
                    HEAD
                    + 'DESCRIPTION = "A test"\n\n\n'
                    + "class Mixin(_Base):\n"
                    + '    bad_inherited = Param("abc", pattern=r"\\d+")\n\n\n'
                    + "class Params(Mixin): ...\n"
                ),
                "app/a.txt": "a",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        self.assertEqual(len(problems), 1)
        self.assertIn("bad_inherited", problems[0])

    def test_the_default_function_of_an_inherited_param_is_checked(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": (
                    HEAD
                    + 'DESCRIPTION = "A test"\n\n\n'
                    + "class Mixin(_Base):\n"
                    + "    bad_func = Param(\n"
                    + '        lambda p: "abc", pattern=r"\\d+"\n    )\n\n\n'
                    + "class Params(Mixin): ...\n"
                ),
                "app/a.txt": "a",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"))

        self.assertEqual(len(problems), 1)
        self.assertIn("bad_func", problems[0])

    def test_a_default_function_of_a_given_param_that_matches_is_fine(
        self,
    ) -> None:
        body = """
        base = Param()
        shout = Param(lambda p: p.base.upper(), pattern=r"[A-Z]+")
        """
        root = write_bootstrap(self, {"a.txt.tmpl": "@BASE@ @SHOUT@"}, body)

        problems = testing.check_bootstrap(load(root), {"base": "abc"})

        self.assertEqual(problems, ())

    def test_a_default_function_of_a_given_param_that_does_not_match(
        self,
    ) -> None:
        # `shout` is no one's business but step 3: no file uses it, so the
        # build is silent about it, and only a default function run with
        # `params` can report it
        root = self.tree(
            {
                "app/__init__.py": (
                    HEAD
                    + 'DESCRIPTION = "A test"\n\n\n'
                    + "class Mixin(_Base):\n"
                    + '    shout = Param(lambda p: p.base, pattern=r"[A-Z]+")\n\n\n'
                    + "class Params(Mixin):\n    base = Param()\n"
                ),
                "app/a.txt.tmpl": "@BASE@",
            }
        )

        problems = testing.check_bootstrap(load(root / "app"), {"base": "abc"})

        self.assertEqual(len(problems), 1)
        self.assertIn("shout", problems[0])

    def test_a_default_function_that_cannot_be_derived_is_left_to_the_build(
        self,
    ) -> None:
        body = """
        base = Param()
        shout = Param(lambda p: p.base, pattern=r"[A-Z]+")
        """
        root = write_bootstrap(self, {"a.txt.tmpl": "@BASE@ @SHOUT@"}, body)

        problems = testing.check_bootstrap(load(root), {})

        # one line: the missing value, from the build, not a default problem
        self.assertEqual(len(problems), 1)
        self.assertIn("base", problems[0])
        self.assertNotIn("shout", problems[0])

    def test_a_default_that_matches_its_pattern_is_fine(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@VERSION_TAG@"},
            r'version_tag = Param("12", pattern=r"\d+")',
        )

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_an_empty_default_with_no_pattern_is_fine(self) -> None:
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@NOTE@"}, 'note = Param("")'
        )

        self.assertEqual(testing.check_bootstrap(load(root)), ())

    def test_a_required_param_with_no_value_is_a_problem_naming_it(
        self,
    ) -> None:
        bootstrap = load(self.required())

        problems = testing.check_bootstrap(bootstrap, {})

        self.assertEqual(len(problems), 1)
        self.assertIn("widget_label", problems[0])

    def test_no_params_at_all_is_the_same_as_an_empty_mapping(self) -> None:
        bootstrap = load(self.required())

        self.assertEqual(
            testing.check_bootstrap(bootstrap),
            testing.check_bootstrap(bootstrap, {}),
        )
        self.assertNotEqual(testing.check_bootstrap(bootstrap), ())

    def test_a_given_value_makes_the_required_param_good(self) -> None:
        bootstrap = load(self.required())

        problems = testing.check_bootstrap(bootstrap, {"widget_label": "ab"})

        self.assertEqual(problems, ())

    def test_an_invalid_value_is_a_problem_naming_the_param(self) -> None:
        bootstrap = load(self.required())

        problems = testing.check_bootstrap(bootstrap, {"widget_label": "A1"})

        self.assertEqual(len(problems), 1)
        self.assertIn("widget_label", problems[0])

    def test_several_faults_give_several_lines_and_no_raise(self) -> None:
        body = """
        lonely_param = Param("x")
        bad_default = Param("abc", pattern=r"\\d+")
        """
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@BAD_DEFAULT@ @CLASS_NAEM@"}, body
        )

        problems = testing.check_bootstrap(load(root))

        self.assertGreaterEqual(len(problems), 3)
        for key in ("lonely_param", "CLASS_NAEM"):
            with self.subTest(key=key):
                self.assertTrue(any(key in line for line in problems))
        self.assertTrue(any("bad_default" in line for line in problems))

    def test_a_good_check_leaves_nothing_behind(self) -> None:
        cwd, tmp = self.sandbox()

        problems = testing.check_bootstrap(load(ENTITY), {"name": "order"})

        self.assertEqual(problems, ())
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(list(tmp.iterdir()), [])

    def test_a_failed_build_leaves_nothing_behind(self) -> None:
        cwd, tmp = self.sandbox()

        problems = testing.check_bootstrap(load(ENTITY), {})

        self.assertNotEqual(problems, ())
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(list(tmp.iterdir()), [])

    def test_the_params_of_the_caller_are_not_mutated(self) -> None:
        params = {"name": "order"}

        testing.check_bootstrap(load(ENTITY), params)

        self.assertEqual(params, {"name": "order"})


class OneLinePerFaultTestCase(TestCase):
    def test_a_conflict_of_bases_is_one_line(self) -> None:
        qr = (
            HEAD
            + "class Q(_Base):\n    q = Param('q')\n\n\n"
            + "class R(_Base):\n    r = Param('r')\n"
        )

        def descriptor(first: str, second: str) -> str:
            return (
                f"{HEAD}from tsttd_pkg import Q, R\n\n"
                'DESCRIPTION = "A test"\n\n\n'
                f"class Params({first}, {second}): ...\n"
            )

        make_domain_tree(
            self,
            "tsttd_pkg",
            {
                "__init__.py": qr,
                "x/__init__.py": descriptor("Q", "R"),
                "y/__init__.py": descriptor("R", "Q"),
                "xy/__init__.py": includes_source(["tsttd/x", "tsttd/y"]),
            },
        )
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

        problems = testing.check("tsttd/xy")

        self.assertEqual(len(problems), 1)

    def test_a_template_that_is_not_utf8_is_one_line(self) -> None:
        root = write_bootstrap(self, {"a.txt.tmpl": b"caf\xe9 \xff\n"})

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertIn("a.txt.tmpl", problems[0])

    def test_a_symlink_to_a_directory_is_one_line(self) -> None:
        root = write_bootstrap(self, {"docs/a.md": "a\n"})
        os.symlink(root / "docs", root / "linked-docs")

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertIn("linked-docs", problems[0])

    def test_a_stray_name_in_params_is_at_most_one_line(self) -> None:
        bootstrap = load(write_bootstrap(self, {"a.txt": "a"}))

        problems = testing.check_bootstrap(bootstrap, {"nope": "x"})

        self.assertLessEqual(len(problems), 1)


class LineBeginsWithIdTestCase(TestCase):
    def test_a_line_of_the_root_begins_with_its_id(self) -> None:
        root = self.required()

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(load(root).id), problems[0])

    def test_a_fault_of_reading_an_include_begins_with_its_id(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(["../nonutf"]),
                "app/own.txt": "own",
                "nonutf/__init__.py": source(),
                "nonutf/a.txt.tmpl": b"caf\xe9 \xff\n",
            }
        )

        problems = testing.check(root / "app")

        self.assertEqual(len(problems), 1)
        self.assertTrue(
            problems[0].startswith(load(root / "nonutf").id), problems[0]
        )

    def test_every_line_of_several_faults_begins_with_an_id(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": includes_source(
                    ["../common"], 'lonely = Param("x")'
                ),
                "app/own.txt.tmpl": "@CLASS_NAEM@",
                "common/__init__.py": source('orphan = Param("x")'),
                "common/c.txt": "c",
            }
        )
        ids = (load(root / "app").id, load(root / "common").id)

        problems = testing.check(root / "app")

        self.assertGreaterEqual(len(problems), 3)
        for line in problems:
            with self.subTest(line=line):
                self.assertTrue(line.startswith(ids), line)


class NotABootstrapErrorTestCase(TestCase):
    def test_a_computed_that_raises_is_one_line_with_its_type(
        self,
    ) -> None:
        body = """
        @computed
        def number(self) -> str:
            raise ValueError("no number")
        """
        root = write_bootstrap(self, {"a.txt.tmpl": "@NUMBER@"}, body)

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(load(root).id), problems[0])
        self.assertIn("ValueError", problems[0])

    def test_a_file_that_cannot_be_read_is_one_line_with_its_type(
        self,
    ) -> None:
        # an `OSError` is no `BootstrapError` of the core: `<id>: <Type>: ...`
        root = write_bootstrap(self, {"x.txt": "x"})
        os.chmod(root / "x.txt", 0)
        self.addCleanup(os.chmod, root / "x.txt", 0o600)
        if os.access(root / "x.txt", os.R_OK):
            self.skipTest("the file is readable anyway (running as root)")

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(load(root).id), problems[0])
        self.assertIn("PermissionError", problems[0])

    def test_a_message_that_begins_with_the_id_is_not_prefixed_again(
        self,
    ) -> None:
        # the core names the id itself in a conflict of bases
        qr = (
            HEAD
            + "class Q(_Base):\n    q = Param('q')\n\n\n"
            + "class R(_Base):\n    r = Param('r')\n"
        )

        def descriptor(first: str, second: str) -> str:
            return (
                f"{HEAD}from tsttd_pkg import Q, R\n\n"
                'DESCRIPTION = "A test"\n\n\n'
                f"class Params({first}, {second}): ...\n"
            )

        make_domain_tree(
            self,
            "tsttd_pkg",
            {
                "__init__.py": qr,
                "x/__init__.py": descriptor("Q", "R"),
                "y/__init__.py": descriptor("R", "Q"),
                "xy/__init__.py": includes_source(["tsttd/x", "tsttd/y"]),
            },
        )
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

        (line,) = testing.check("tsttd/xy")

        self.assertTrue(line.startswith("tsttd/xy: "), line)
        self.assertEqual(line.count("tsttd/xy: "), 1)

    def test_a_default_function_that_raises_is_a_line_naming_the_param(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": (
                    HEAD
                    + 'DESCRIPTION = "A test"\n\n\n'
                    + "class Mixin(_Base):\n"
                    + "    boom = Param(\n"
                    + '        lambda p: 1 / 0, pattern=r"\\d+"\n    )\n\n\n'
                    + "class Params(Mixin): ...\n"
                ),
                "app/a.txt": "a",
            }
        )

        problems = testing.check(root / "app")

        self.assertEqual(len(problems), 1)
        self.assertIn("boom", problems[0])


class NonStrValueTestCase(TestCase):
    def test_a_computed_that_returns_an_int_is_one_line(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "n=@COUNT@"},
            "@computed\ndef count(self) -> str:\n    return 3\n",
        )

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(load(root).id), problems[0])
        self.assertIn("count", problems[0])
        self.assertIn("int", problems[0])

    def test_a_default_that_returns_an_int_is_one_line(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "n=@COUNT@"},
            "count = Param(lambda p: 3)",
        )

        problems = testing.check(root)

        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith(load(root).id), problems[0])
        self.assertIn("count", problems[0])
        self.assertIn("int", problems[0])


class CheckTestCase(TestCase):
    def test_a_good_bootstrap_by_a_path_has_no_problem(self) -> None:
        self.assertEqual(testing.check(ENTITY, {"name": "order"}), ())

    def test_a_path_object_is_a_reference_too(self) -> None:
        self.assertEqual(testing.check(FIXTURES / "entity", {"name": "x"}), ())

    def test_a_good_bootstrap_by_an_id_has_no_problem(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        self.assertEqual(testing.check("good/entity", {"name": "order"}), ())

    def test_a_faulty_bootstrap_by_a_path_gives_its_problems(self) -> None:
        problems = testing.check(FIXTURES / "typo", {"name": "x"})

        self.assertTrue(any("CLASS_NAEM" in line for line in problems))

    def test_a_missing_required_param_is_a_problem_naming_it(self) -> None:
        problems = testing.check(self.required())

        self.assertEqual(len(problems), 1)
        self.assertIn("widget_label", problems[0])

    def test_a_broken_descriptor_is_one_problem(self) -> None:
        problems = testing.check(FIXTURES / "broken_raises")

        self.assertEqual(len(problems), 1)
        self.assertIn("boom", problems[0])

    def test_a_missing_directory_is_one_problem(self) -> None:
        missing = make_tmp(self) / "nothing"

        problems = testing.check(missing)

        self.assertEqual(len(problems), 1)
        self.assertIn("nothing", problems[0])

    def test_a_directory_with_no_descriptor_is_one_problem(self) -> None:
        problems = testing.check(FIXTURES / "no_init")

        self.assertEqual(len(problems), 1)
        self.assertIn("no_init", problems[0])

    def test_a_path_that_is_a_file_is_one_problem(self) -> None:
        root = self.tree({"plain.txt": "not a directory"})

        problems = testing.check(root / "plain.txt")

        self.assertEqual(len(problems), 1)
        self.assertIn("plain.txt", problems[0])

    def test_a_cycle_of_includes_is_one_problem(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": includes_source(["../b"]),
                "b/__init__.py": includes_source(["../a"]),
            }
        )

        problems = testing.check(root / "a")

        self.assertEqual(len(problems), 1)
        self.assertRegex(problems[0], r"a -> b -> a")

    def test_an_unknown_id_is_one_problem_naming_it(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        problems = testing.check("good/nothing")

        self.assertEqual(len(problems), 1)
        self.assertIn("good/nothing", problems[0])


class BuiltTestCase(TestCase):
    def test_it_gives_the_built_tree_while_inside(self) -> None:
        with testing.built(ENTITY, {"name": "order"}) as path:
            self.assertIsInstance(path, Path)
            self.assertEqual(
                (path / "order.py").read_text(), "class Order: ...\n"
            )
            self.assertTrue((path / ".gitignore").is_file())
            self.assertTrue((path / "docs" / "notes.txt").is_file())
            self.assertFalse((path / "@PYTHON_NAME@.py.tmpl").exists())

    def test_the_directory_is_removed_on_exit(self) -> None:
        with testing.built(ENTITY, {"name": "order"}) as path:
            inside = path

        self.assertFalse(inside.exists())

    def test_the_directory_is_removed_on_an_exception_in_the_body(
        self,
    ) -> None:
        with self.assertRaises(ZeroDivisionError):
            with testing.built(ENTITY, {"name": "order"}) as path:
                inside = path
                1 / 0

        self.assertFalse(inside.exists())

    def test_a_bootstrap_by_an_id_is_built(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        with testing.built("good/entity", {"name": "order"}) as path:
            self.assertTrue((path / "order.py").is_file())

    def test_a_missing_param_is_the_error_of_the_build(self) -> None:
        with self.assertRaises(errors.MissingParamsError):
            with testing.built(ENTITY):
                self.fail("the body must not run")  # pragma: no cover

    def test_a_bootstrap_that_cannot_be_loaded_is_raised(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            with testing.built(FIXTURES / "broken_raises"):
                self.fail("the body must not run")  # pragma: no cover

    def test_the_error_of_the_build_leaves_nothing_behind(self) -> None:
        cwd, tmp = self.sandbox()

        with self.assertRaises(errors.InvalidParamError):
            with testing.built(ENTITY, {"name": "../../etc"}):
                pass  # pragma: no cover

        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(list(tmp.iterdir()), [])

    def test_nothing_is_written_outside_the_directory(self) -> None:
        cwd, tmp = self.sandbox()

        with testing.built(ENTITY, {"name": "order"}) as path:
            self.assertEqual(path.parent, tmp)
            self.assertEqual(list(cwd.iterdir()), [])
            self.assertEqual(list(tmp.iterdir()), [path])

        self.assertEqual(list(tmp.iterdir()), [])

    def test_the_params_of_the_caller_are_not_mutated(self) -> None:
        params = {"name": "order"}

        with testing.built(ENTITY, params):
            pass

        self.assertEqual(params, {"name": "order"})


def run_case(case: type[unittest.TestCase]) -> unittest.TestResult:
    """Run a case that the outer run does not collect, as a nested run."""
    result = unittest.TestResult()
    unittest.TestLoader().loadTestsFromTestCase(case).run(result)
    return result


def failure_text(result: unittest.TestResult) -> str:
    """What the failures say (not the errors: those are a crash)."""
    return "\n".join(text for _, text in result.failures)


class BootstrapContractMixinTestCase(TestCase):
    def domain(self, files: dict[str, str | bytes]) -> None:
        """The domain `tsttd` with `files`."""
        make_domain_tree(self, "tsttd_pkg", files)
        patch_entry_points(self, [("tsttd", "tsttd_pkg")])

    def test_a_good_domain_passes(self) -> None:
        self.domain(
            {
                "one/__init__.py": source('a = Param("x")'),
                "one/f.txt.tmpl": "@A@",
                "two/__init__.py": source(),
                "two/f.txt": "f",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        result = run_case(Case)

        self.assertEqual(result.testsRun, 1)
        self.assertEqual((result.failures, result.errors), ([], []))

    def test_a_domain_that_names_a_deprecated_value_passes_and_logs(
        self,
    ) -> None:
        self.domain(
            {
                "one/__init__.py": source(
                    'old = Param("x", deprecated="use @NEW@")'
                ),
                "one/f.txt.tmpl": "@OLD@",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        with self.assertLogs("py_bootstrap", level="WARNING") as logged:
            result = run_case(Case)

        self.assertEqual(result.testsRun, 1)
        self.assertEqual((result.failures, result.errors), ([], []))
        self.assertIn(
            "@OLD@ is deprecated: use @NEW@",
            [record.getMessage() for record in logged.records],
        )

    def test_the_required_params_come_from_params_by_id(self) -> None:
        self.domain(
            {
                "one/__init__.py": source("widget_label = Param()"),
                "one/f.txt.tmpl": "@WIDGET_LABEL@",
                "two/__init__.py": source(),
                "two/f.txt": "f",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"
            PARAMS = {"tsttd/one": {"widget_label": "x"}}

        result = run_case(Case)

        self.assertEqual((result.failures, result.errors), ([], []))

    def test_params_may_name_a_bootstrap_by_either_spelling(self) -> None:
        self.domain(
            {
                "op_policy/__init__.py": source("widget_label = Param()"),
                "op_policy/f.txt.tmpl": "@WIDGET_LABEL@",
            }
        )
        for key in ("tsttd/op-policy", "tsttd/op_policy"):
            with self.subTest(key=key):

                class Case(testing.BootstrapContractMixin, unittest.TestCase):
                    DOMAIN = "tsttd"
                    PARAMS = {key: {"widget_label": "x"}}

                result = run_case(Case)

                self.assertEqual((result.failures, result.errors), ([], []))

    def test_a_required_param_with_no_value_is_a_failure_naming_it(
        self,
    ) -> None:
        self.domain(
            {
                "one/__init__.py": source("widget_label = Param()"),
                "one/f.txt.tmpl": "@WIDGET_LABEL@",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("widget_label", failure_text(result))

    def test_a_failing_bootstrap_does_not_hide_the_others(self) -> None:
        self.domain(
            {
                "bad_one/__init__.py": source(),
                "bad_one/f.txt.tmpl": "@CLASS_NAEM@",
                "fine/__init__.py": source(),
                "fine/f.txt": "f",
                "bad_two/__init__.py": source('lonely_param = Param("x")'),
                "bad_two/f.txt": "f",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 2)
        text = failure_text(result)
        self.assertIn("CLASS_NAEM", text)
        self.assertIn("lonely_param", text)

    def test_a_bootstrap_shown_broken_is_a_failure_with_its_reason(
        self,
    ) -> None:
        use_domains(self, [("good", "tstdom_good")])

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "good"
            PARAMS = {"good/entity": {"name": "x"}}

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertIn("good/broken", failure_text(result))
        self.assertIn("boom", failure_text(result))

    def test_a_domain_that_failed_whole_is_a_failure_with_its_reason(
        self,
    ) -> None:
        use_domains(self, [("explodes", "tstdom_explodes")])

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "explodes"

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertGreaterEqual(len(result.failures), 1)
        self.assertIn("tstdom_explodes", failure_text(result))
        self.assertIn("must not be imported", failure_text(result))

    def test_an_empty_domain_is_a_failure(self) -> None:
        use_domains(self, [("nobootstraps", "tstdom_empty")])

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "nobootstraps"

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("nobootstraps", failure_text(result))

    def test_an_unknown_domain_is_a_failure(self) -> None:
        use_domains(self, [("other", "tstdom_other")])

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "nosuchdomain"

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("nosuchdomain", failure_text(result))

    def test_a_bootstrap_that_all_hides_is_not_tested_on_its_own(self) -> None:
        self.domain(
            {
                "__init__.py": '__all__ = ["shown"]\n',
                "shown/__init__.py": source(),
                "shown/f.txt": "f",
                "hidden/__init__.py": source("secret_param = Param()"),
                "hidden/f.txt.tmpl": "@SECRET_PARAM@",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        result = run_case(Case)

        self.assertEqual((result.failures, result.errors), ([], []))

    def test_only_the_bootstraps_of_the_domain_are_tested(self) -> None:
        bad = {
            "bad/__init__.py": source(),
            "bad/f.txt.tmpl": "@CLASS_NAEM@",
        }
        make_domain_tree(
            self,
            "tsttd_pkg",
            {"one/__init__.py": source(), "one/f.txt": "f"},
        )
        make_domain_tree(self, "tsttdother_pkg", bad)
        make_domain_tree(self, "tsttdx_pkg", bad)
        patch_entry_points(
            self,
            [
                ("tsttd", "tsttd_pkg"),
                ("tsttdother", "tsttdother_pkg"),
                ("tsttdx", "tsttdx_pkg"),
            ],
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"

        result = run_case(Case)

        self.assertEqual((result.failures, result.errors), ([], []))
        self.assertEqual(result.testsRun, 1)

    def test_a_key_of_params_that_is_no_bootstrap_is_a_failure(self) -> None:
        self.domain({"one/__init__.py": source(), "one/f.txt": "f"})

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"
            PARAMS = {"tsttd/onee": {"x": "y"}}

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertGreaterEqual(len(result.failures), 1)
        self.assertIn("tsttd/onee", failure_text(result))

    def test_a_key_of_params_that_all_hides_is_a_failure(self) -> None:
        self.domain(
            {
                "__init__.py": '__all__ = ["shown"]\n',
                "shown/__init__.py": source(),
                "shown/f.txt": "f",
                "hidden/__init__.py": source(),
                "hidden/f.txt": "f",
            }
        )

        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "tsttd"
            PARAMS = {"tsttd/hidden": {}}

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertGreaterEqual(len(result.failures), 1)
        self.assertIn("tsttd/hidden", failure_text(result))

    def test_a_class_with_no_domain_is_a_failure_that_says_so(self) -> None:
        class Case(testing.BootstrapContractMixin, unittest.TestCase):
            pass

        result = run_case(Case)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("DOMAIN", failure_text(result))


class MixinTestCase(unittest.TestCase):
    def test_the_mixin_is_not_a_test_case(self) -> None:
        self.assertFalse(
            issubclass(testing.BootstrapContractMixin, unittest.TestCase)
        )

    def test_the_loader_finds_no_test_in_the_module(self) -> None:
        suite = unittest.TestLoader().loadTestsFromModule(testing)

        self.assertEqual(suite.countTestCases(), 0)


class NothingOutsideTestCase(TestCase):
    def test_the_environment_is_not_touched(self) -> None:
        before = dict(os.environ)

        testing.check(ENTITY, {"name": "order"})

        self.assertEqual(dict(os.environ), before)


class DeprecatedTestCase(TestCase):
    def test_a_deprecated_own_value_that_no_file_uses_is_no_problem(
        self,
    ) -> None:
        body = """
        old = Param("x", deprecated="use @NEW@")

        @computed(deprecated="use @NEW@")
        def old_too(self) -> str:
            return "v"
        """
        root = write_bootstrap(self, {"a.txt": "plain"}, body)

        self.assertEqual(testing.check_bootstrap(load(root)), ())
        self.assertEqual(testing.check(root), ())

    def test_an_unmarked_value_is_a_problem_beside_a_deprecated_one(
        self,
    ) -> None:
        body = """
        old = Param("x", deprecated="use @NEW@")
        lonely_param = Param("x")
        """
        root = write_bootstrap(self, {"a.txt": "plain"}, body)

        for problems in (
            testing.check_bootstrap(load(root)),
            testing.check(root),
        ):
            with self.subTest(problems=problems):
                self.assertTrue(any("lonely_param" in p for p in problems))
                self.assertFalse(
                    any(re.search(r"\bold\b", p) for p in problems)
                )

    def test_a_value_read_only_by_a_deprecated_unused_one_is_a_problem(
        self,
    ) -> None:
        body = """
        base_value = Param("x")

        @computed(deprecated="use @NEW@")
        def old(self) -> str:
            return self.base_value
        """
        root = write_bootstrap(self, {"a.txt": "plain"}, body)

        problems = testing.check(root)

        self.assertTrue(any("base_value" in line for line in problems))

    def test_a_use_of_a_deprecated_value_is_logged_and_passes(self) -> None:
        with self.assertLogs("py_bootstrap", level="WARNING") as logged:
            problems = testing.check(FIXTURES / "deprecated_includer")

        self.assertEqual(problems, ())
        self.assertIn(
            "@OLD@ is deprecated: use @NEW@",
            [record.getMessage() for record in logged.records],
        )

    def test_the_includee_with_its_own_deprecated_value_passes(self) -> None:
        self.assertEqual(testing.check(FIXTURES / "deprecated_includee"), ())
