"""Composition and the domain: `INCLUDES`, the `Params` and the `__all__`
of a domain package, seen through `load`, `build`, `describe`, `export`,
`list_bootstraps` and `main`."""

import os
import unittest
from pathlib import Path, PurePosixPath

import py_bootstrap
from py_bootstrap import errors
from py_bootstrap.bootstrap import collect_files, compose_params
from py_bootstrap.discovery import list_bootstraps, load
from tests.helpers import (
    DOMAINS,
    IMPORT_LOG,
    clear_import_log,
    isolate_logging,
    make_domain_tree,
    make_tmp,
    patch_entry_points,
    purge_path_modules,
    run,
    use_domains,
    write_files,
)

HEAD = "from py_bootstrap.params import Param, Params as _Base\n\n"


LOG_IMPORT = (
    "from tests.helpers import IMPORT_LOG\n\nIMPORT_LOG.append(__name__)\n"
)
"""Lines for a descriptor: it counts its own imports in `IMPORT_LOG`."""

QR = (
    HEAD
    + "class Q(_Base):\n    q = Param('q')\n\n\n"
    + "class R(_Base):\n    r = Param('r')\n"
)
"""The source of a domain package with two classes to combine in both
orders; a descriptor takes them from `tstcomp_pkg`."""


def qr_descriptor(first: str, second: str) -> str:
    """A bootstrap of `tstcomp` whose `Params` is `(first, second)`."""
    return (
        f"{HEAD}from tstcomp_pkg import Q, R\n\n"
        'DESCRIPTION = "A test"\n\n\n'
        f"class Params({first}, {second}): ...\n"
    )


def descriptor(includes: object = None, body: str = "...") -> str:
    """The source of an `__init__.py`: `INCLUDES` if given, a `Params`."""
    text = HEAD + 'DESCRIPTION = "A test"\n'
    if includes is not None:
        text += f"INCLUDES = {includes!r}\n"
    return text + f"\n\nclass Params(_Base):\n    {body}\n"


class TestCase(unittest.TestCase):
    def setUp(self) -> None:
        purge_path_modules(self)
        isolate_logging(self)

    def tree(self, files: dict[str, str | bytes]) -> Path:
        """Bootstraps by path side by side in a temporary directory."""
        return write_files(make_tmp(self), files)

    def domain(
        self, files: dict[str, str | bytes], name: str = "tstcomp"
    ) -> None:
        """The domain `<name>` from the package `<name>_pkg`."""
        make_domain_tree(self, f"{name}_pkg", files)
        patch_entry_points(self, [(name, f"{name}_pkg")])


class IncludesByPathTestCase(TestCase):
    def test_the_files_of_an_include_by_a_relative_path_are_built(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/own.txt": "own\n",
                "common/__init__.py": descriptor(),
                "common/shared.txt": "shared\n",
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build(root / "app", dest)

        self.assertEqual((dest / "own.txt").read_text(), "own\n")
        self.assertEqual((dest / "shared.txt").read_text(), "shared\n")
        self.assertFalse((dest / "__init__.py").exists())

    def test_includes_holds_the_loaded_ones_in_order(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../zed", "../common"]),
                "zed/__init__.py": descriptor(),
                "common/__init__.py": descriptor(),
            }
        )

        bootstrap = load(root / "app")

        self.assertEqual(
            [include.id for include in bootstrap.includes], ["zed", "common"]
        )
        self.assertEqual(bootstrap.includes[0].root, root / "zed")

    def test_no_includes_is_an_empty_tuple(self) -> None:
        root = self.tree({"app/__init__.py": descriptor()})

        self.assertEqual(load(root / "app").includes, ())

    def test_includes_may_be_a_tuple(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(("../common",)),
                "common/__init__.py": descriptor(),
            }
        )

        self.assertEqual(len(load(root / "app").includes), 1)

    def test_a_path_of_an_include_is_relative_to_the_include_itself(
        self,
    ) -> None:
        root = self.tree(
            {
                "one/app/__init__.py": descriptor(["../../two/mid"]),
                "two/mid/__init__.py": descriptor(["../base"]),
                "two/base/__init__.py": descriptor(),
                "two/base/base.txt": "base\n",
            }
        )

        bootstrap = load(root / "one" / "app")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("base.txt")}
        )

    def test_the_params_of_an_include_are_the_params_of_the_includer(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/a.txt.tmpl": "@COLOR@ @SIZE@\n",
                "common/__init__.py": descriptor(
                    body='size = Param("big")\n    color = Param("blue")'
                ),
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build(root / "app", dest, color="red")

        self.assertEqual((dest / "a.txt").read_text(), "red big\n")
        self.assertEqual(
            {
                p["name"]
                for p in py_bootstrap.describe(root / "app")["optional"]
            },
            {"color", "size"},
        )

    def test_describe_lists_the_files_of_the_includes(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/own.txt": "o\n",
                "common/__init__.py": descriptor(),
                "common/shared.txt": "s\n",
            }
        )

        data = py_bootstrap.describe(root / "app")

        self.assertEqual(data["files"], ["own.txt", "shared.txt"])

    def test_the_cli_accepts_an_option_of_an_include(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/a.txt.tmpl": "@COLOR@\n",
                "common/__init__.py": descriptor(body='color = Param("blue")'),
            }
        )
        dest = make_tmp(self) / "out"

        code, _, err = run(
            ["build", str(root / "app"), "--dest", str(dest), "--color", "red"]
        )

        self.assertEqual((code, err), (0, ""))
        self.assertEqual((dest / "a.txt").read_text(), "red\n")

    def test_an_include_by_an_id_of_an_installed_domain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        root = self.tree(
            {
                "app/__init__.py": descriptor(["good/entity"]),
                "app/own.txt": "o\n",
            }
        )
        dest = make_tmp(self) / "out"

        bootstrap = load(root / "app")
        py_bootstrap.build(root / "app", dest, name="order")

        self.assertEqual(bootstrap.includes[0].id, "good/entity")
        self.assertTrue((dest / "own.txt").is_file())
        self.assertTrue((dest / "order.py").is_file())

    def test_includes_that_are_not_a_list_of_str_are_broken(self) -> None:
        cases = {
            "a str": '"../common"',
            "a number": "3",
            "a list of numbers": "[1]",
            "a dict": '{"a": "b"}',
            "None": "None",
        }
        for label, text in cases.items():
            with self.subTest(label):
                root = self.tree(
                    {
                        "app/__init__.py": descriptor()
                        + f"INCLUDES = {text}\n",
                        "common/__init__.py": descriptor(),
                    }
                )

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(root / "app")

                self.assertIn("INCLUDES", str(caught.exception))
                self.assertEqual(caught.exception.id, "app")


class IncludeErrorsTestCase(TestCase):
    def test_a_cycle_is_an_include_error_with_the_chain(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b"]),
                "b/__init__.py": descriptor(["../a"]),
            }
        )

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertRegex(str(caught.exception), r"a -> b -> a(?! ->)")

    def test_a_bootstrap_that_includes_itself_is_a_cycle(self) -> None:
        root = self.tree({"a/__init__.py": descriptor(["../a"])})

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertRegex(str(caught.exception), r"a -> a(?! ->)")

    def test_a_diamond_is_no_cycle(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b", "../c"]),
                "b/__init__.py": descriptor(["../d"]),
                "c/__init__.py": descriptor(["../d"]),
                "d/__init__.py": descriptor(),
                "d/d.txt": "d\n",
            }
        )

        bootstrap = load(root / "a")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("d.txt")}
        )

    def test_an_unknown_id_is_an_include_error_with_the_chain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        root = self.tree({"a/__init__.py": descriptor(["good/nope"])})

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertIn("a -> good/nope", str(caught.exception))

    def test_an_unknown_domain_is_an_include_error(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        root = self.tree({"a/__init__.py": descriptor(["nodom/x"])})

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertIn("nodom/x", str(caught.exception))

    def test_a_directory_with_no_descriptor_is_an_include_error(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../plain"]),
                "plain/x.txt": "x\n",
            }
        )

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertIn("a -> plain", str(caught.exception))

    def test_a_path_that_is_not_there_is_an_include_error(self) -> None:
        root = self.tree({"a/__init__.py": descriptor(["../missing"])})

        with self.assertRaises(errors.IncludeError):
            load(root / "a")

    def test_a_clash_of_two_includes_is_found_when_building(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b", "../c"]),
                "b/__init__.py": descriptor(),
                "b/same.txt": "b\n",
                "c/__init__.py": descriptor(),
                "c/same.txt": "c\n",
            }
        )
        dest = make_tmp(self) / "out"

        with self.assertRaises(errors.IncludeError) as caught:
            py_bootstrap.build(root / "a", dest)

        self.assertEqual(caught.exception.args[1], PurePosixPath("same.txt"))
        self.assertFalse(dest.exists())

    def test_an_error_of_an_include_is_printed_by_main(self) -> None:
        root = self.tree({"a/__init__.py": descriptor(["../missing"])})

        code, out, err = run(["build", str(root / "a")])

        self.assertEqual((code, out), (1, ""))
        self.assertIn("a -> missing", err)

    def test_a_broken_include_is_a_broken_bootstrap_of_the_include(
        self,
    ) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b"]),
                "b/__init__.py": "raise RuntimeError('boom')\n",
            }
        )

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(root / "a")

        self.assertEqual(caught.exception.id, "b")
        self.assertIn("a -> b", str(caught.exception))
        self.assertIn("boom", caught.exception.reason)

    def test_an_include_inside_the_includer_is_an_include_error(self) -> None:
        for inner in ("inner", "_common"):
            with self.subTest(inner=inner):
                root = self.tree(
                    {
                        "app/__init__.py": descriptor([f"./{inner}"]),
                        f"app/{inner}/__init__.py": descriptor(),
                    }
                )

                with self.assertRaises(errors.IncludeError) as caught:
                    load(root / "app")

                self.assertIn("inside", str(caught.exception))

    def test_a_path_include_may_name_an_underscore_directory(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../_common"]),
                "_common/__init__.py": descriptor(),
                "_common/c.txt": "c\n",
            }
        )

        bootstrap = load(root / "app")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("c.txt")}
        )

    def test_an_underscore_name_by_an_id_is_an_include_error(self) -> None:
        self.domain({"_x/__init__.py": descriptor()})
        root = self.tree({"app/__init__.py": descriptor(["tstcomp/_x"])})

        with self.assertRaises(errors.IncludeError):
            load(root / "app")

    def test_two_directories_of_one_name_are_no_cycle(self) -> None:
        root = self.tree(
            {
                "x/common/__init__.py": descriptor(["../../y/common"]),
                "y/common/__init__.py": descriptor(),
                "y/common/y.txt": "y\n",
            }
        )

        bootstrap = load(root / "x" / "common")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("y.txt")}
        )

    def test_a_cycle_between_directories_of_one_name_is_found(self) -> None:
        root = self.tree(
            {
                "x/common/__init__.py": descriptor(["../../y/common"]),
                "y/common/__init__.py": descriptor(["../../x/common"]),
            }
        )

        with self.assertRaises(errors.IncludeError):
            load(root / "x" / "common")

    def test_a_clash_deeper_names_the_owners_of_the_files(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b", "../c"]),
                "b/__init__.py": descriptor(["../d"]),
                "c/__init__.py": descriptor(),
                "c/same.txt": "c\n",
                "d/__init__.py": descriptor(),
                "d/same.txt": "d\n",
            }
        )
        bootstrap = load(root / "a")

        with self.assertRaises(errors.IncludeError) as caught:
            collect_files(bootstrap)

        message = str(caught.exception)
        self.assertRegex(message, r"\bd\b")
        self.assertRegex(message, r"\bc\b")
        self.assertNotRegex(message, r"\bb\b")

    def test_a_diamond_with_an_override_is_a_clash_the_includer_settles(
        self,
    ) -> None:
        files = {
            "b/__init__.py": descriptor(["../d"]),
            "b/shared.txt": "b overrides\n",
            "c/__init__.py": descriptor(["../d"]),
            "d/__init__.py": descriptor(),
            "d/shared.txt": "d\n",
        }
        clash = self.tree(
            {**files, "a/__init__.py": descriptor(["../b", "../c"])}
        )
        settled = self.tree(
            {
                **files,
                "a/__init__.py": descriptor(["../b", "../c"]),
                "a/shared.txt": "a\n",
            }
        )

        with self.assertRaises(errors.IncludeError):
            collect_files(load(clash / "a"))
        owner = collect_files(load(settled / "a"))[PurePosixPath("shared.txt")]

        self.assertEqual(owner.owner, "a")


class DomainIncludesTestCase(TestCase):
    def test_a_bootstrap_of_a_domain_includes_by_an_id(self) -> None:
        self.domain(
            {
                "base/__init__.py": descriptor(),
                "base/base.txt": "base\n",
                "app/__init__.py": descriptor(["tstcomp/base"]),
                "app/app.txt": "app\n",
            }
        )

        bootstrap = load("tstcomp/app")

        self.assertEqual([i.id for i in bootstrap.includes], ["tstcomp/base"])
        self.assertEqual(
            set(collect_files(bootstrap)),
            {PurePosixPath("app.txt"), PurePosixPath("base.txt")},
        )
        self.assertEqual(
            {f.owner for f in collect_files(bootstrap).values()},
            {"tstcomp/app", "tstcomp/base"},
        )

    def test_a_bootstrap_of_a_domain_may_include_one_of_another(self) -> None:
        make_domain_tree(
            self,
            "tstother_pkg",
            {"base/__init__.py": descriptor(), "base/base.txt": "b\n"},
        )
        make_domain_tree(
            self,
            "tstmine_pkg",
            {"app/__init__.py": descriptor(["tstother/base"])},
        )
        patch_entry_points(
            self, [("tstother", "tstother_pkg"), ("tstmine", "tstmine_pkg")]
        )

        bootstrap = load("tstmine/app")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("base.txt")}
        )

    def test_a_path_in_the_includes_of_a_domain_bootstrap_is_broken(
        self,
    ) -> None:
        self.domain(
            {
                "base/__init__.py": descriptor(),
                "app/__init__.py": descriptor(["../base"]),
            }
        )

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("tstcomp/app")

        self.assertEqual(caught.exception.id, "tstcomp/app")
        self.assertIn("tstcomp/app", str(caught.exception))

    def test_every_form_of_a_path_is_refused_in_a_domain(self) -> None:
        for number, text in enumerate(
            ("./base", "../base", "/tmp/base", "~/base")
        ):
            with self.subTest(text=text):
                domain = f"tstform{number}"
                self.domain(
                    {
                        "base/__init__.py": descriptor(),
                        "app/__init__.py": descriptor([text]),
                    },
                    domain,
                )

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(f"{domain}/app")

                self.assertEqual(caught.exception.id, f"{domain}/app")

    def test_a_bootstrap_by_a_path_may_include_a_sibling_by_a_path(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "common/__init__.py": descriptor(),
            }
        )

        self.assertEqual(len(load(root / "app").includes), 1)

    def test_the_domain_class_of_the_include_comes_along(self) -> None:
        self.domain(
            {
                "__init__.py": HEAD
                + "\n\nclass Params(_Base):\n"
                + "    region = Param('eu')\n",
                "base/__init__.py": descriptor(),
                "app/__init__.py": descriptor(["tstcomp/base"]),
                "app/a.txt.tmpl": "@REGION@\n",
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build("tstcomp/app", dest, region="us")

        self.assertEqual((dest / "a.txt").read_text(), "us\n")

    def test_a_domain_param_of_an_include_in_another_domain_is_accepted(
        self,
    ) -> None:
        make_domain_tree(
            self,
            "tstbase_pkg",
            {
                "__init__.py": HEAD
                + "\n\nclass Params(_Base):\n"
                + "    region = Param('eu')\n",
                "base/__init__.py": descriptor(),
            },
        )
        root = self.tree(
            {
                "app/__init__.py": descriptor(["tstbase/base"]),
                "app/a.txt.tmpl": "@REGION@\n",
            }
        )
        patch_entry_points(self, [("tstbase", "tstbase_pkg")])
        dest = make_tmp(self) / "out"

        code, _, err = run(
            ["build", str(root / "app"), "--dest", str(dest), "--region", "us"]
        )
        data = py_bootstrap.describe(root / "app")

        self.assertEqual((code, err), (0, ""))
        self.assertEqual((dest / "a.txt").read_text(), "us\n")
        self.assertEqual([p["name"] for p in data["optional"]], ["region"])


class DomainParamsTestCase(TestCase):
    DOMAIN = HEAD + "\n\nclass Params(_Base):\n    region = Param('eu')\n"

    def test_the_domain_class_is_the_params_of_the_domain_package(self) -> None:
        self.domain({"__init__.py": self.DOMAIN, "e/__init__.py": descriptor()})

        bootstrap = load("tstcomp/e")

        if bootstrap.domain_params is None:
            self.fail("no domain params")
        self.assertIn("region", bootstrap.domain_params.options())
        self.assertNotIn("region", bootstrap.params.options())
        self.assertIn("region", compose_params(bootstrap).options())

    def test_the_domain_class_is_mixed_into_every_bootstrap(self) -> None:
        self.domain(
            {
                "__init__.py": self.DOMAIN,
                "e/__init__.py": descriptor(),
                "e/r.txt.tmpl": "@REGION@\n",
                "f/__init__.py": descriptor(body='color = Param("c")'),
                "f/r.txt.tmpl": "@REGION@\n",
            }
        )

        for name in ("e", "f"):
            with self.subTest(name=name):
                described = py_bootstrap.describe(f"tstcomp/{name}")

                self.assertIn(
                    "region", [p["name"] for p in described["optional"]]
                )

    def test_the_own_param_wins_over_the_domain_one(self) -> None:
        self.domain(
            {
                "__init__.py": self.DOMAIN,
                "e/__init__.py": descriptor(body="region = Param('own')"),
                "e/a.txt.tmpl": "@REGION@\n",
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build("tstcomp/e", dest)

        self.assertEqual((dest / "a.txt").read_text(), "own\n")

    def test_a_domain_with_no_class_has_no_domain_params(self) -> None:
        self.domain({"e/__init__.py": descriptor()})

        self.assertIsNone(load("tstcomp/e").domain_params)

    def test_a_bootstrap_by_a_path_has_no_domain_params(self) -> None:
        root = self.tree({"app/__init__.py": descriptor()})

        self.assertIsNone(load(root / "app").domain_params)

    def test_a_class_that_is_not_a_params_is_broken_for_every_bootstrap(
        self,
    ) -> None:
        self.domain(
            {
                "__init__.py": "class Params: ...\n",
                "e/__init__.py": descriptor(),
                "f/__init__.py": descriptor(),
            }
        )

        for name in ("e", "f"):
            with self.subTest(name=name):
                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(f"tstcomp/{name}")

                self.assertEqual(caught.exception.id, f"tstcomp/{name}")
                self.assertIn("Params", caught.exception.reason)

    def test_a_reserved_name_in_the_domain_class_is_broken(self) -> None:
        self.domain(
            {
                "__init__.py": HEAD
                + "\n\nclass Params(_Base):\n    dest = Param('x')\n",
                "e/__init__.py": descriptor(),
                "f/__init__.py": descriptor(),
            }
        )

        for name in ("e", "f"):
            with self.subTest(name=name):
                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(f"tstcomp/{name}")

                self.assertIn("dest", caught.exception.reason)

    def test_list_reports_a_bad_domain_class_as_broken(self) -> None:
        self.domain(
            {
                "__init__.py": "class Params: ...\n",
                "e/__init__.py": descriptor(),
                "f/__init__.py": descriptor(),
            }
        )

        listed = {item.id: item for item in list_bootstraps()}

        for name in ("tstcomp/e", "tstcomp/f"):
            with self.subTest(name=name):
                self.assertIn(name, listed)
                self.assertTrue(listed[name].reason)


class AllTestCase(TestCase):
    FILES: dict[str, str | bytes] = {
        "__init__.py": '__all__ = ["shown"]\n',
        "shown/__init__.py": descriptor(["tstcomp/hidden"]),
        "hidden/__init__.py": descriptor(),
        "hidden/h.txt": "h\n",
    }

    def test_list_shows_only_the_names_of_all(self) -> None:
        self.domain(self.FILES)

        listed = list_bootstraps()

        self.assertEqual([item.id for item in listed], ["tstcomp/shown"])

    def test_a_tuple_works_as_well(self) -> None:
        self.domain({**self.FILES, "__init__.py": '__all__ = ("shown",)\n'})

        self.assertEqual(
            [item.id for item in list_bootstraps()], ["tstcomp/shown"]
        )

    def test_a_hidden_id_is_unknown_and_not_offered(self) -> None:
        self.domain(self.FILES)
        calls = {
            "load": lambda dest: load("tstcomp/hidden"),
            "build": lambda dest: py_bootstrap.build("tstcomp/hidden", dest),
            "describe": lambda dest: py_bootstrap.describe("tstcomp/hidden"),
            "export": lambda dest: py_bootstrap.export("tstcomp/hidden", dest),
        }

        for label, call in calls.items():
            with self.subTest(label):
                dest = make_tmp(self) / "out"

                with self.assertRaises(errors.UnknownBootstrapError) as caught:
                    call(dest)

                self.assertEqual(caught.exception.id, "tstcomp/hidden")
                self.assertIn("not offered", str(caught.exception))
                self.assertFalse(dest.exists())

    def test_a_hidden_bootstrap_may_be_included_by_id(self) -> None:
        self.domain(self.FILES)

        bootstrap = load("tstcomp/shown")

        self.assertEqual([i.id for i in bootstrap.includes], ["tstcomp/hidden"])
        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("h.txt")}
        )

    def test_a_hidden_bootstrap_may_be_included_from_a_path(self) -> None:
        self.domain(self.FILES)
        root = self.tree({"app/__init__.py": descriptor(["tstcomp/hidden"])})

        bootstrap = load(root / "app")

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("h.txt")}
        )

    def test_a_name_with_no_bootstrap_is_listed_as_broken(self) -> None:
        self.domain(
            {**self.FILES, "__init__.py": '__all__ = ["shown", "ghost"]\n'}
        )

        listed = {item.id: item for item in list_bootstraps()}

        self.assertEqual(set(listed), {"tstcomp/shown", "tstcomp/ghost"})
        self.assertIsNone(listed["tstcomp/shown"].reason)
        self.assertIn("ghost", listed["tstcomp/ghost"].reason or "")

    def test_an_all_that_is_not_a_list_of_str_is_broken(self) -> None:
        cases = {
            "a str": '"shown"',
            "numbers": "[1]",
            "a mixed list": '["shown", 2]',
            "None": "None",
        }
        for number, (label, text) in enumerate(cases.items()):
            with self.subTest(label):
                domain = f"tstall{number}"
                self.domain(
                    {
                        "__init__.py": f"__all__ = {text}\n",
                        "shown/__init__.py": descriptor(),
                        "other/__init__.py": descriptor(),
                    },
                    domain,
                )

                for name in ("shown", "other"):
                    with self.assertRaises(
                        errors.BrokenBootstrapError
                    ) as caught:
                        load(f"{domain}/{name}")

                    self.assertIn("__all__", caught.exception.reason)
                listed = {item.id: item for item in list_bootstraps()}
                self.assertEqual(
                    {
                        name
                        for name, item in listed.items()
                        if name.startswith(domain + "/") and item.reason
                    },
                    {f"{domain}/shown", f"{domain}/other"},
                )

    def test_a_domain_without_all_offers_every_bootstrap(self) -> None:
        self.domain(
            {"a/__init__.py": descriptor(), "b/__init__.py": descriptor()}
        )

        self.assertEqual(
            [item.id for item in list_bootstraps()],
            ["tstcomp/a", "tstcomp/b"],
        )

    def test_a_directory_beginning_with_an_underscore_is_no_bootstrap(
        self,
    ) -> None:
        self.domain(
            {"a/__init__.py": descriptor(), "_h/__init__.py": descriptor()}
        )

        self.assertEqual([item.id for item in list_bootstraps()], ["tstcomp/a"])
        with self.assertRaises(errors.UnknownBootstrapError):
            load("tstcomp/_h")

    def test_an_underscore_name_in_all_is_not_a_bootstrap_either(self) -> None:
        self.domain(
            {
                "__init__.py": '__all__ = ["a", "_h"]\n',
                "a/__init__.py": descriptor(),
                "_h/__init__.py": descriptor(),
            }
        )

        with self.assertRaises(errors.UnknownBootstrapError):
            load("tstcomp/_h")
        listed = {item.id: item for item in list_bootstraps()}
        self.assertIsNone(listed["tstcomp/a"].reason)
        self.assertIn("__all__", listed["tstcomp/_h"].reason or "")
        self.assertEqual(listed["tstcomp/_h"].description, "")

    def test_an_underscore_directory_cannot_be_included_by_id(self) -> None:
        self.domain(
            {
                "a/__init__.py": descriptor(["tstcomp/_h"]),
                "_h/__init__.py": descriptor(),
            }
        )

        with self.assertRaises(errors.IncludeError):
            load("tstcomp/a")


class ListWithBrokenIncludesTestCase(TestCase):
    def test_a_bootstrap_with_a_broken_include_is_listed_as_broken(
        self,
    ) -> None:
        self.domain(
            {
                "good/__init__.py": descriptor(),
                "bad/__init__.py": descriptor(["tstcomp/ghost"]),
            }
        )

        listed = {item.id: item for item in list_bootstraps()}

        self.assertEqual(set(listed), {"tstcomp/good", "tstcomp/bad"})
        self.assertIsNone(listed["tstcomp/good"].reason)
        self.assertIn("ghost", listed["tstcomp/bad"].reason or "")

    def test_a_cycle_is_listed_as_broken_and_the_others_still_are_listed(
        self,
    ) -> None:
        self.domain(
            {
                "a/__init__.py": descriptor(["tstcomp/b"]),
                "b/__init__.py": descriptor(["tstcomp/a"]),
                "c/__init__.py": descriptor(),
            }
        )

        listed = {item.id: item for item in list_bootstraps()}

        self.assertIn("->", listed["tstcomp/a"].reason or "")
        self.assertIn("->", listed["tstcomp/b"].reason or "")
        self.assertIsNone(listed["tstcomp/c"].reason)

    def test_a_path_in_a_domain_include_is_listed_as_broken(self) -> None:
        self.domain(
            {
                "a/__init__.py": descriptor(["../c"]),
                "c/__init__.py": descriptor(),
            }
        )

        listed = {item.id: item for item in list_bootstraps()}

        self.assertIsNotNone(listed["tstcomp/a"].reason)
        self.assertIsNone(listed["tstcomp/c"].reason)

    def test_main_list_prints_it_as_broken_and_exits_with_zero(self) -> None:
        self.domain(
            {
                "good/__init__.py": descriptor(),
                "bad/__init__.py": descriptor(["tstcomp/ghost"]),
            }
        )

        code, out, _ = run(["list"])

        self.assertEqual(code, 0)
        self.assertIn("tstcomp/good", out)
        self.assertRegex(out, r"tstcomp/bad\s+BROKEN: .*ghost")


class ExportWithIncludesTestCase(TestCase):
    def layout(self) -> Path:
        return self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/own.txt": "own\n",
                "common/__init__.py": descriptor(),
                "common/shared.txt": "shared\n",
            }
        )

    def test_the_copy_is_the_bootstrap_alone(self) -> None:
        root = self.layout()
        dest = make_tmp(self) / "copy"

        written = py_bootstrap.export(root / "app", dest)

        self.assertEqual(
            sorted(p.name for p in written), ["__init__.py", "own.txt"]
        )
        self.assertFalse((dest / "shared.txt").exists())
        self.assertEqual(
            (dest / "__init__.py").read_text(),
            (root / "app" / "__init__.py").read_text(),
        )

    def test_the_dry_run_lists_the_bootstrap_alone(self) -> None:
        root = self.layout()
        dest = make_tmp(self) / "copy"

        written = py_bootstrap.export(root / "app", dest, dry_run=True)

        self.assertEqual(
            sorted(p.name for p in written), ["__init__.py", "own.txt"]
        )
        self.assertFalse(dest.exists())

    def test_an_export_whose_include_cannot_be_found_is_an_include_error(
        self,
    ) -> None:
        root = self.tree({"app/__init__.py": descriptor(["../missing"])})
        dest = make_tmp(self) / "copy"

        with self.assertRaises(errors.IncludeError):
            py_bootstrap.export(root / "app", dest)

        self.assertFalse(dest.exists())

    def test_the_copy_works_where_its_include_is_reachable(self) -> None:
        root = self.layout()
        dest = root / "copy"

        py_bootstrap.export(root / "app", dest)
        built = make_tmp(self) / "out"
        py_bootstrap.build(dest, built)

        self.assertEqual(
            sorted(p.name for p in built.iterdir()), ["own.txt", "shared.txt"]
        )

    def test_the_copy_fails_where_its_include_is_not_reachable(self) -> None:
        root = self.layout()
        dest = root / "deep" / "copy"

        py_bootstrap.export(root / "app", dest)

        with self.assertRaises(errors.IncludeError):
            load(dest)

    def test_a_domain_bootstrap_is_copied_without_its_includes_and_domain(
        self,
    ) -> None:
        self.domain(
            {
                "__init__.py": HEAD
                + "\n\nclass Params(_Base):\n    region = Param('eu')\n",
                "base/__init__.py": descriptor(),
                "base/base.txt": "b\n",
                "app/__init__.py": descriptor(["tstcomp/base"]),
                "app/app.txt": "a\n",
            }
        )
        dest = make_tmp(self) / "copy"

        py_bootstrap.export("tstcomp/app", dest)

        self.assertEqual(
            sorted(p.name for p in dest.iterdir()), ["__init__.py", "app.txt"]
        )
        self.assertIn("tstcomp/base", (dest / "__init__.py").read_text())

    def test_main_export_copies_the_bootstrap_alone(self) -> None:
        root = self.layout()
        dest = make_tmp(self) / "copy"

        code, out, err = run(["export", str(root / "app"), "--dest", str(dest)])

        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("shared.txt", out)
        self.assertIn("own.txt", out)


class MainWithIncludesTestCase(TestCase):
    def test_a_dry_run_lists_the_files_of_the_includes(self) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(["../common"]),
                "app/own.txt": "o\n",
                "common/__init__.py": descriptor(),
                "common/shared.txt": "s\n",
            }
        )
        dest = make_tmp(self) / "out"

        code, out, _ = run(
            ["build", str(root / "app"), "--dest", str(dest), "--dry-run"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(out.split(), ["own.txt", "shared.txt"])
        self.assertFalse(dest.exists())


class NestedChainTestCase(TestCase):
    def test_a_broken_include_nested_in_a_domain_bootstrap_has_the_chain(
        self,
    ) -> None:
        self.domain(
            {
                "pathy/__init__.py": descriptor(["../other"]),
                "other/__init__.py": descriptor(),
            },
            "rconf",
        )
        root = self.tree({"p/nest/__init__.py": descriptor(["rconf/pathy"])})

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(root / "p" / "nest")

        self.assertEqual(caught.exception.id, "rconf/pathy")
        self.assertIn("nest -> rconf/pathy", str(caught.exception))


class OpenedOnceTestCase(TestCase):
    def test_an_include_reached_along_two_ways_is_imported_once(self) -> None:
        clear_import_log(self)
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b", "../c"]),
                "b/__init__.py": descriptor(["../d"]),
                "c/__init__.py": descriptor(["../d"]),
                "d/__init__.py": descriptor(body='dd = Param("x")')
                + LOG_IMPORT,
            }
        )

        bootstrap = load(root / "a")

        self.assertEqual(len(IMPORT_LOG), 1)
        via_b = bootstrap.includes[0].includes[0]
        via_c = bootstrap.includes[1].includes[0]
        self.assertIs(via_b.params, via_c.params)

    def test_the_two_ways_give_one_class_in_the_composed_params(self) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b", "../c"]),
                "b/__init__.py": descriptor(["../d"]),
                "c/__init__.py": descriptor(["../d"]),
                "d/__init__.py": descriptor(body='dd = Param("x")'),
            }
        )

        composed = compose_params(load(root / "a"))

        copies = [k for k in composed.__mro__ if "dd" in vars(k)]
        self.assertEqual(len(copies), 1)

    def test_a_repeated_include_is_imported_once_and_builds(self) -> None:
        clear_import_log(self)
        root = self.tree(
            {
                "app/__init__.py": descriptor(
                    ["../common", "../common/../common", "../common"]
                ),
                "common/__init__.py": descriptor(body='cc = Param("x")')
                + LOG_IMPORT,
                "common/c.txt": "c\n",
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build(root / "app", dest)

        self.assertEqual(len(IMPORT_LOG), 1)
        self.assertEqual((dest / "c.txt").read_text(), "c\n")

    def test_the_same_id_listed_twice_builds(self) -> None:
        self.domain(
            {
                "base/__init__.py": descriptor(),
                "base/b.txt": "b\n",
                "app/__init__.py": descriptor(["tstcomp/base", "tstcomp/base"]),
            }
        )
        dest = make_tmp(self) / "out"

        py_bootstrap.build("tstcomp/app", dest)

        self.assertEqual((dest / "b.txt").read_text(), "b\n")


class InsideAndContainsTestCase(TestCase):
    def test_an_include_inside_a_bootstrap_above_the_includer_is_refused(
        self,
    ) -> None:
        root = self.tree(
            {
                "a/__init__.py": descriptor(["../b"]),
                "a/sub/__init__.py": descriptor(),
                "b/__init__.py": descriptor(["../a/sub"]),
            }
        )

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "a")

        self.assertIn("inside", str(caught.exception))

    def test_an_include_that_contains_its_includer_is_refused(self) -> None:
        root = self.tree(
            {
                "r/up/__init__.py": descriptor(),
                "r/up/inner/__init__.py": descriptor(["../"]),
            }
        )

        with self.assertRaises(errors.IncludeError) as caught:
            load(root / "r" / "up" / "inner")

        self.assertRegex(str(caught.exception), "inside|contains")

    def test_a_sibling_include_is_fine(self) -> None:
        root = self.tree(
            {
                "r/a/__init__.py": descriptor(["../b"]),
                "r/b/__init__.py": descriptor(),
            }
        )

        self.assertEqual(len(load(root / "r" / "a").includes), 1)


class SameSourceTestCase(TestCase):
    def test_two_directories_of_one_name_bringing_one_path_are_a_clash(
        self,
    ) -> None:
        root = self.tree(
            {
                "app/__init__.py": descriptor(
                    ["../one/common", "../two/common"]
                ),
                "one/common/__init__.py": descriptor(),
                "one/common/same.txt": "1\n",
                "two/common/__init__.py": descriptor(),
                "two/common/same.txt": "2\n",
            }
        )
        bootstrap = load(root / "app")

        with self.assertRaises(errors.IncludeError):
            collect_files(bootstrap)

    def test_one_directory_by_an_id_and_by_a_path_is_no_clash(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        directory = DOMAINS / "tstdom_good" / "entity"
        root = self.tree(
            {"app/__init__.py": descriptor(["good/entity", str(directory)])}
        )

        files = collect_files(load(root / "app"))

        self.assertEqual(set(files), {PurePosixPath("@PYTHON_NAME@.py.tmpl")})


class LinkedCycleTestCase(TestCase):
    def test_a_cycle_through_a_symlinked_directory_is_found(self) -> None:
        package = make_domain_tree(
            self,
            "tstlink_pkg",
            {
                "a/__init__.py": descriptor(["tstlink/b"]),
                "b/__init__.py": descriptor(["tstlink/a"]),
            },
            linked=True,
        )
        patch_entry_points(self, [("tstlink", "tstlink_pkg")])

        with self.assertRaises(errors.IncludeError) as caught:
            load(package / "a")

        self.assertRegex(
            str(caught.exception), r"^a -> tstlink/b -> tstlink/a(?! ->)"
        )


class ListComposesTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.domain(
            {
                "__init__.py": QR,
                "x/__init__.py": qr_descriptor("Q", "R"),
                "y/__init__.py": qr_descriptor("R", "Q"),
                "xy/__init__.py": descriptor(["tstcomp/x", "tstcomp/y"]),
                "b/__init__.py": descriptor(),
                "b/same.txt": "b\n",
                "c/__init__.py": descriptor(),
                "c/same.txt": "c\n",
                "clash/__init__.py": descriptor(["tstcomp/b", "tstcomp/c"]),
                "fine/__init__.py": descriptor(["tstcomp/b"]),
            }
        )

    def test_a_bootstrap_whose_params_cannot_be_combined_is_broken(
        self,
    ) -> None:
        listed = {item.id: item for item in list_bootstraps()}
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            py_bootstrap.build("tstcomp/xy", make_tmp(self) / "out")

        reason = listed["tstcomp/xy"].reason
        self.assertTrue(reason)
        self.assertIn(reason or "", str(caught.exception))

    def test_a_bootstrap_with_a_file_clash_is_broken(self) -> None:
        listed = {item.id: item for item in list_bootstraps()}
        with self.assertRaises(errors.IncludeError) as caught:
            py_bootstrap.build("tstcomp/clash", make_tmp(self) / "out")

        reason = listed["tstcomp/clash"].reason
        self.assertTrue(reason)
        self.assertIn(reason or "", str(caught.exception))
        self.assertIn("same.txt", reason or "")

    def test_a_good_bootstrap_with_includes_is_still_good(self) -> None:
        listed = {item.id: item for item in list_bootstraps()}

        self.assertIsNone(listed["tstcomp/fine"].reason)
        self.assertEqual(listed["tstcomp/fine"].description, "A test")
        self.assertIsNone(listed["tstcomp/b"].reason)


class ConflictNamesTestCase(TestCase):
    def test_the_domain_class_of_the_includer_is_named_as_the_domain(
        self,
    ) -> None:
        self.domain(
            {
                "__init__.py": QR + "\n\nclass Params(R, Q): ...\n",
                "x/__init__.py": qr_descriptor("Q", "R")
                + 'INCLUDES = ["tstcomp/z"]\n',
                "z/__init__.py": descriptor(),
            }
        )

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            compose_params(load("tstcomp/x"))

        reason = caught.exception.reason
        self.assertIn("the domain tstcomp", reason)
        self.assertIn("tstcomp/x", reason)
        self.assertNotIn("tstcomp/z", reason)

    def test_the_domain_class_of_an_include_is_named_by_the_include(
        self,
    ) -> None:
        make_domain_tree(
            self,
            "tstcomp_pkg",
            {
                "__init__.py": QR,
                "x/__init__.py": qr_descriptor("Q", "R")
                + 'INCLUDES = ["tstother/inc"]\n',
            },
        )
        make_domain_tree(
            self,
            "tstother_pkg",
            {
                "__init__.py": "from tstcomp_pkg import Q, R\n"
                + HEAD
                + "\n\nclass Params(R, Q): ...\n",
                "inc/__init__.py": descriptor(),
            },
        )
        patch_entry_points(
            self, [("tstcomp", "tstcomp_pkg"), ("tstother", "tstother_pkg")]
        )

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            compose_params(load("tstcomp/x"))

        reason = caught.exception.reason
        self.assertIn("tstcomp/x", reason)
        self.assertIn("tstother/inc", reason)
        self.assertNotIn("domain tstother", reason)


PICKY = (
    HEAD
    + "class Picky(_Base):\n"
    + "    def __init_subclass__(cls, **kwargs):\n"
    + "        super().__init_subclass__(**kwargs)\n"
    + "        if len(cls.__bases__) > 1:\n"
    + "            raise ValueError('picky about the bases')\n"
)
"""A domain package whose `Params` base refuses a class of two bases."""


class ForeignParamsTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.domain(
            {
                "__init__.py": PICKY,
                "b/__init__.py": descriptor(),
                "bad/__init__.py": HEAD
                + "from tstcomp_pkg import Picky\n\n"
                + 'DESCRIPTION = "A test"\nINCLUDES = ["tstcomp/b"]\n\n\n'
                + "class Params(Picky): ...\n",
            }
        )

    def test_list_shows_it_as_broken_with_the_error_and_lists_the_rest(
        self,
    ) -> None:
        listed = {item.id: item for item in list_bootstraps()}

        self.assertIn(
            "picky about the bases", listed["tstcomp/bad"].reason or ""
        )
        self.assertIsNone(listed["tstcomp/b"].reason)

    def test_build_and_describe_say_it_is_broken(self) -> None:
        for call in (
            lambda: py_bootstrap.build("tstcomp/bad", make_tmp(self) / "out"),
            lambda: py_bootstrap.describe("tstcomp/bad"),
        ):
            with self.subTest(call=call):
                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    call()

                self.assertIn("picky about the bases", str(caught.exception))


class ListWithAFileErrorTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        package = make_domain_tree(
            self,
            "tstcomp_pkg",
            {
                "good/__init__.py": descriptor(),
                "bad/__init__.py": descriptor(),
                "bad/docs/a.md": "a\n",
            },
        )
        os.symlink(package / "bad" / "docs", package / "bad" / "linked-docs")
        patch_entry_points(self, [("tstcomp", "tstcomp_pkg")])

    def test_a_symlink_to_a_directory_makes_the_bootstrap_broken(self) -> None:
        listed = {item.id: item for item in list_bootstraps()}

        self.assertIn("linked-docs", listed["tstcomp/bad"].reason or "")
        self.assertIsNone(listed["tstcomp/good"].reason)

    def test_main_list_prints_it_as_broken_and_exits_with_zero(self) -> None:
        code, out, _ = run(["list"])

        self.assertEqual(code, 0)
        self.assertIn("tstcomp/good", out)
        self.assertRegex(out, r"tstcomp/bad\s+BROKEN: .*linked-docs")


class LoadAgainTestCase(TestCase):
    def test_a_second_load_of_a_path_sees_the_changed_descriptor(self) -> None:
        root = self.tree({"a/__init__.py": descriptor(body='v = Param("one")')})
        first = load(root / "a")

        write_files(
            root, {"a/__init__.py": descriptor(body='v = Param("two")')}
        )
        second = load(root / "a")

        self.assertEqual(first.params().v, "one")
        self.assertEqual(second.params().v, "two")
        self.assertIsNot(first.params, second.params)


class IdAndPathTestCase(TestCase):
    def test_one_directory_by_an_id_and_by_a_path_is_opened_twice(self) -> None:
        # Intended: the key of an opened include is the pair (id or path),
        # so the same directory reached both ways is two bootstraps with two
        # classes. It does no harm: no clash, no error.
        use_domains(self, [("good", "tstdom_good")])
        directory = DOMAINS / "tstdom_good" / "entity"
        root = self.tree(
            {"app/__init__.py": descriptor(["good/entity", str(directory)])}
        )

        bootstrap = load(root / "app")

        by_id, by_path = bootstrap.includes
        self.assertEqual(by_id.root.resolve(), by_path.root.resolve())
        self.assertIsNot(by_id.params, by_path.params)
        self.assertTrue(compose_params(bootstrap))
        self.assertEqual(
            set(collect_files(bootstrap)),
            {PurePosixPath("@PYTHON_NAME@.py.tmpl")},
        )
