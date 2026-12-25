import json
import unittest
from pathlib import Path

import py_bootstrap
from py_bootstrap import errors
from py_bootstrap.describe import describe, describe_bootstrap
from py_bootstrap.discovery import load
from tests.helpers import (
    FIXTURES,
    chdir,
    forbid_entry_points,
    isolate_git,
    make_tmp,
    use_domains,
    write_bootstrap,
)

ENTITY = FIXTURES / "entity"
GIT = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"

ENTITY_DATA = {
    "id": "entity",
    "description": "Entity of an ingot",
    "required": [
        {
            "name": "name",
            "pattern": "[a-z][a-z0-9]*([-_][a-z0-9]+)*",
            "cli_help": "kebab or snake case",
            "reason": None,
            "deprecated": None,
        }
    ],
    "optional": [],
    "files": [".gitignore", "@PYTHON_NAME@.py", "README.md", "docs/notes.txt"],
    "next_steps": [],
}


class DescribeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)

    def test_a_bootstrap_by_path_is_a_dict_of_its_params_and_files(
        self,
    ) -> None:
        data = describe(ENTITY)

        self.assertEqual(data, ENTITY_DATA)

    def test_the_keys_are_in_the_documented_order(self) -> None:
        data = describe(ENTITY)

        self.assertEqual(
            list(data),
            [
                "id",
                "description",
                "required",
                "optional",
                "files",
                "next_steps",
            ],
        )

    def test_the_next_steps_are_the_texts_as_written(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            "who = Param('me')",
            header='NEXT_STEPS = "  Wire @WHO@.\\n"',
        )

        data = describe(root)

        self.assertEqual(data["next_steps"], ["Wire @WHO@."])
        self.assertEqual([item["name"] for item in data["optional"]], ["who"])

    def test_the_keys_of_an_entry_are_in_the_documented_order(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@REQ@ @OPT@ @DER@\n"},
            "req = Param()\nopt = Param('v')\nder = Param(lambda p: 'd')",
        )

        data = describe(root)

        self.assertEqual(
            list(data["required"][0]),
            ["name", "pattern", "cli_help", "reason", "deprecated"],
        )
        for entry in data["optional"]:
            self.assertEqual(
                list(entry),
                [
                    "name",
                    "pattern",
                    "cli_help",
                    "default",
                    "default_from",
                    "deprecated",
                ],
            )

    def test_a_string_reference_is_the_same_as_a_path(self) -> None:
        self.assertEqual(describe(str(ENTITY)), describe(ENTITY))

    def test_a_reference_beginning_with_dot_slash_is_a_path(self) -> None:
        chdir(self, FIXTURES)

        data = describe("./entity")

        self.assertEqual(data, ENTITY_DATA)

    def test_the_dict_is_plain_data_that_json_takes(self) -> None:
        data = describe(ENTITY)

        self.assertEqual(json.loads(json.dumps(data)), data)

    def test_the_files_are_sorted_with_placeholders_as_written(self) -> None:
        root = write_bootstrap(
            self,
            {
                "b.txt": "",
                "dot-env.tmpl": "@NAME@\n",
                "@NAME@/z.py.tmpl": "",
                "a/c.txt": "",
            },
            "name = Param()",
        )

        data = describe(root)

        self.assertEqual(
            data["files"], [".env", "@NAME@/z.py", "a/c.txt", "b.txt"]
        )

    def test_the_description_is_whole_as_written(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": ""},
            description="Title\n\n  Second line.\nThird \u2713\n",
        )

        data = describe(root)

        self.assertEqual(
            data["description"], "Title\n\n  Second line.\nThird \u2713\n"
        )

    def test_required_and_optional_follow_plan_describe_in_its_order(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@ZED@ @BETA@ @ALPHA@ @WORD@ @APP@\n"},
            """
            zed = Param(cli_help="last", pattern="z+")
            beta = Param("b", cli_help="the beta")
            alpha = Param("a", pattern="a*")
            word = Param()
            app = Param("", cli_help="empty")
            """,
        )

        data = describe(root)

        self.assertEqual(
            data["required"],
            [
                {
                    "name": "zed",
                    "pattern": "z+",
                    "cli_help": "last",
                    "reason": None,
                    "deprecated": None,
                },
                {
                    "name": "word",
                    "pattern": "",
                    "cli_help": "",
                    "reason": None,
                    "deprecated": None,
                },
            ],
        )
        self.assertEqual(
            data["optional"],
            [
                {
                    "name": "alpha",
                    "pattern": "a*",
                    "cli_help": "",
                    "default": "a",
                    "default_from": None,
                    "deprecated": None,
                },
                {
                    "name": "app",
                    "pattern": "",
                    "cli_help": "empty",
                    "default": "",
                    "default_from": None,
                    "deprecated": None,
                },
                {
                    "name": "beta",
                    "pattern": "",
                    "cli_help": "the beta",
                    "default": "b",
                    "default_from": None,
                    "deprecated": None,
                },
            ],
        )

    def test_a_param_that_nothing_uses_is_not_listed(self) -> None:
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@USED@\n"}, "used = Param()\nunused = Param()"
        )

        data = describe(root)

        self.assertEqual([p["name"] for p in data["required"]], ["used"])
        self.assertEqual(data["optional"], [])

    def test_an_empty_default_is_the_empty_string(self) -> None:
        root = write_bootstrap(self, {"a.txt.tmpl": "@X@\n"}, 'x = Param("")')

        data = describe(root)

        self.assertEqual(data["optional"][0]["default"], "")

    def test_a_bootstrap_with_nothing_to_ask_has_empty_lists(self) -> None:
        root = write_bootstrap(self, {})

        data = describe(root)

        self.assertEqual(data["required"], [])
        self.assertEqual(data["optional"], [])
        self.assertEqual(data["files"], [])

    def test_a_derived_default_is_null(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@X@\n"},
            'x = Param(lambda p: "derived", cli_help="how it is derived")',
        )

        data = describe(root)

        self.assertEqual(
            data["optional"],
            [
                {
                    "name": "x",
                    "pattern": "",
                    "cli_help": "how it is derived",
                    "default": None,
                    "default_from": "derived",
                    "deprecated": None,
                }
            ],
        )

    def test_a_derived_default_that_works_is_optional_with_null(self) -> None:
        isolate_git(self, GIT)
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@AUTHOR@\n"},
            "from py_bootstrap.params import git_config\n"
            "author = Param(git_config('user.name'), cli_help='from git')",
        )

        data = describe(root)

        self.assertEqual(data["required"], [])
        self.assertEqual(
            data["optional"],
            [
                {
                    "name": "author",
                    "pattern": "",
                    "cli_help": "from git",
                    "default": None,
                    "default_from": "git config user.name",
                    "deprecated": None,
                }
            ],
        )

    def test_a_derived_default_that_cannot_be_derived_is_required(
        self,
    ) -> None:
        isolate_git(self, None)
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@AUTHOR@\n"},
            "from py_bootstrap.params import git_config\n"
            "author = Param(git_config('user.name'), cli_help='from git')",
        )

        data = describe(root)

        self.assertEqual(
            data["required"],
            [
                {
                    "name": "author",
                    "pattern": "",
                    "cli_help": "from git",
                    "reason": "git config user.name is not set",
                    "deprecated": None,
                }
            ],
        )
        self.assertEqual(data["optional"], [])

    def test_nothing_is_written_and_no_param_is_needed(self) -> None:
        cwd = make_tmp(self)
        chdir(self, cwd)
        before = sorted(
            p.name for p in ENTITY.rglob("*") if "__pycache__" not in p.parts
        )

        describe(ENTITY)

        self.assertEqual(list(cwd.iterdir()), [])
        after = sorted(
            p.name for p in ENTITY.rglob("*") if "__pycache__" not in p.parts
        )
        self.assertEqual(before, after)

    def test_an_id_is_loaded_from_its_domain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        data = describe("good/entity")

        self.assertEqual(data["id"], "good/entity")
        self.assertEqual(data["description"], "Entity of a domain")
        self.assertEqual(data["files"], ["@PYTHON_NAME@.py"])
        self.assertEqual([p["name"] for p in data["required"]], ["name"])

    def test_an_unknown_id_is_an_error(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        with self.assertRaises(errors.UnknownBootstrapError):
            describe("good/nothing")

    def test_a_broken_bootstrap_is_an_error(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            describe(FIXTURES / "broken_raises")

    def test_an_undeclared_placeholder_is_an_error(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError):
            describe(FIXTURES / "typo")

    def test_it_is_exported(self) -> None:
        self.assertIn("describe", py_bootstrap.__all__)
        self.assertIs(py_bootstrap.describe, describe)


class DescribeBootstrapTestCase(unittest.TestCase):
    def test_a_loaded_bootstrap_gives_the_same_dict_as_its_reference(
        self,
    ) -> None:
        data = describe_bootstrap(load(str(ENTITY)))

        self.assertEqual(data, ENTITY_DATA)
        self.assertEqual(data, describe(Path(ENTITY)))

    def test_an_undeclared_placeholder_is_an_error(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError):
            describe_bootstrap(load(str(FIXTURES / "typo")))


class DeprecatedTestCase(unittest.TestCase):
    def test_a_deprecated_required_param_gives_its_reason_as_the_last_key(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@ @NEW@\n"},
            "old = Param(cli_help='was it', deprecated='use @NEW@')\n"
            "new = Param()",
        )

        data = describe(root)

        old, new = data["required"]
        self.assertEqual(
            old,
            {
                "name": "old",
                "pattern": "",
                "cli_help": "was it",
                "reason": None,
                "deprecated": "use @NEW@",
            },
        )
        self.assertEqual(list(old)[-1], "deprecated")
        self.assertIsNone(new["deprecated"])

    def test_a_deprecated_optional_param_gives_its_reason_as_the_last_key(
        self,
    ) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@ @NEW@ @DER@\n"},
            "old = Param('x', deprecated='use @NEW@')\n"
            "new = Param('y')\n"
            "der = Param(lambda p: 'd', deprecated='use @NEW@')",
        )

        data = describe(root)

        by_name = {entry["name"]: entry for entry in data["optional"]}
        self.assertEqual(by_name["old"]["deprecated"], "use @NEW@")
        self.assertEqual(by_name["der"]["deprecated"], "use @NEW@")
        self.assertIsNone(by_name["new"]["deprecated"])
        for entry in data["optional"]:
            self.assertEqual(list(entry)[-1], "deprecated")

    def test_a_deprecated_computed_is_in_neither_list(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@OLD@\n"},
            "@computed(deprecated='use @NEW@')\n"
            "def old(self) -> str:\n    return 'v'",
        )

        data = describe(root)

        self.assertEqual((data["required"], data["optional"]), ([], []))

    def test_the_dict_with_a_reason_is_plain_data_that_json_takes(self) -> None:
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@OLD@\n"}, "old = Param('x', deprecated='r')"
        )

        data = describe(root)

        self.assertEqual(json.loads(json.dumps(data)), data)

    def test_describe_gives_no_warning_and_logs_nothing(self) -> None:
        root = write_bootstrap(
            self, {"a.txt.tmpl": "@OLD@\n"}, "old = Param('x', deprecated='r')"
        )

        with self.assertNoLogs("py_bootstrap", level="WARNING"):
            describe(root)
