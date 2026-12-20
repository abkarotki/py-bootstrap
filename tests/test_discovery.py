import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from py_bootstrap import errors
from py_bootstrap.discovery import find_domains, is_path, load, split_id
from py_bootstrap.params import NameParams, Params
from tests.helpers import (
    DOMAINS,
    FIXTURES,
    chdir,
    forbid_entry_points,
    make_tmp,
    patch_entry_points,
    purge_path_modules,
    use_domains,
    write_files,
)

DOMAIN_ENTRIES = [("good", "tstdom_good"), ("explodes", "tstdom_explodes")]


class SplitIdTestCase(unittest.TestCase):
    def test_an_id_is_a_domain_and_a_name(self) -> None:
        self.assertEqual(split_id("py/library"), ("py", "library"))
        self.assertEqual(split_id("ingots/entity"), ("ingots", "entity"))

    def test_what_is_not_two_parts_is_unknown(self) -> None:
        for text in ("library", "", "a/b/c", "/b", "a/", "/"):
            with self.subTest(text=text):
                with self.assertRaises(errors.UnknownBootstrapError) as caught:
                    split_id(text)

                self.assertEqual(caught.exception.id, text)


class IsPathTestCase(unittest.TestCase):
    def test_a_reference_that_begins_like_a_path_is_one(self) -> None:
        for text in ("./a", "../a", "/a", "/", "~", "~/a", "~user/a", "./py/x"):
            with self.subTest(text=text):
                self.assertTrue(is_path(text))

    def test_any_other_reference_is_an_id(self) -> None:
        for text in ("py/library", "library", "a/b", ".hidden/x", "x/./y", "."):
            with self.subTest(text=text):
                self.assertFalse(is_path(text))

    def test_the_file_system_is_not_looked_at(self) -> None:
        chdir(self, FIXTURES)

        self.assertFalse(is_path("entity"))
        self.assertFalse(is_path("entity/x"))


class FindDomainsTestCase(unittest.TestCase):
    def test_the_domains_are_the_entry_point_names_sorted(self) -> None:
        patch_entry_points(
            self, [("zed", "tstdom_other"), ("good", "tstdom_good")]
        )

        self.assertEqual(find_domains(), ("good", "zed"))

    def test_another_group_is_not_a_domain(self) -> None:
        patch_entry_points(self, [("good", "tstdom_good")])

        self.assertNotIn("decoy", find_domains())

    def test_no_package_is_imported(self) -> None:
        use_domains(self, DOMAIN_ENTRIES)

        domains = find_domains()

        self.assertEqual(domains, ("explodes", "good"))
        self.assertNotIn("tstdom_explodes", sys.modules)
        self.assertNotIn("tstdom_good", sys.modules)

    def test_no_domain_is_an_empty_tuple(self) -> None:
        patch_entry_points(self, [])

        self.assertEqual(find_domains(), ())


class LoadByPathTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        purge_path_modules(self)

    def test_two_directories_of_one_name_load_each_its_own(self) -> None:
        descriptor = (
            "from py_bootstrap.params import Params\n\n"
            'DESCRIPTION = "{}"\n\n\n'
            "class Params(Params): ...\n"
        )
        first = write_files(
            make_tmp(self) / "x", {"__init__.py": descriptor.format("First")}
        )
        second = write_files(
            make_tmp(self) / "x", {"__init__.py": descriptor.format("Second")}
        )

        self.assertEqual(load(first).description, "First")
        self.assertEqual(load(second).description, "Second")
        self.assertEqual(load(first).description, "First")

    def test_a_directory_is_the_bootstrap_itself(self) -> None:
        bootstrap = load(FIXTURES / "entity")

        self.assertEqual(bootstrap.id, "entity")
        self.assertEqual(
            bootstrap.root.resolve(), (FIXTURES / "entity").resolve()
        )
        self.assertEqual(bootstrap.description, "Entity of an ingot")
        self.assertTrue(issubclass(bootstrap.params, NameParams))
        self.assertIsNone(bootstrap.domain_params)
        self.assertEqual(bootstrap.includes, ())

    def test_a_string_with_a_leading_slash_is_a_path(self) -> None:
        bootstrap = load(str(FIXTURES / "entity"))

        self.assertEqual(bootstrap.id, "entity")

    def test_a_relative_reference_is_read_from_the_working_directory(
        self,
    ) -> None:
        chdir(self, FIXTURES)

        self.assertEqual(load("./entity").id, "entity")
        chdir(self, FIXTURES / "entity")
        self.assertEqual(load("../command").id, "command")

    def test_a_tilde_is_the_home_directory(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, {"HOME": str(FIXTURES)}))

        self.assertEqual(load("~/entity").id, "entity")

    def test_the_params_class_is_the_class_of_the_descriptor(self) -> None:
        bootstrap = load(FIXTURES / "command")

        self.assertEqual(
            set(bootstrap.params.options()), {"name", "description"}
        )
        self.assertIn("description", vars(bootstrap.params))
        self.assertNotIn("name", vars(bootstrap.params))

    def test_a_directory_with_no_descriptor_is_not_a_bootstrap(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load(FIXTURES / "no_init")

    def test_a_directory_that_is_not_there_is_not_a_bootstrap(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load(FIXTURES / "nowhere")

    def test_a_descriptor_with_no_description_is_not_a_bootstrap(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load(FIXTURES / "broken_no_description")

    def test_a_descriptor_that_raises_is_broken_with_the_reason(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_raises")

        self.assertEqual(caught.exception.id, "broken_raises")
        self.assertIn("boom", caught.exception.reason)

    def test_a_descriptor_with_no_params_class_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_no_params")

        self.assertEqual(caught.exception.id, "broken_no_params")

    def test_a_broken_bootstrap_does_not_break_its_neighbour(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load(FIXTURES / "broken_raises")

        self.assertEqual(load(FIXTURES / "entity").id, "entity")

    def test_a_param_with_a_reserved_name_is_broken(self) -> None:
        reserved = (
            "dest",
            "force",
            "skip_existing",
            "dry_run",
            "verbosity",
            "help",
            "reference",
            "on_conflict",
        )
        for name in reserved:
            with self.subTest(name=name):
                root = write_files(
                    make_tmp(self) / f"reserved_{name}",
                    {
                        "__init__.py": (
                            "from py_bootstrap.params import Param, Params\n\n"
                            'DESCRIPTION = "Reserved"\n\n\n'
                            "class Params(Params):\n"
                            f'    {name} = Param("x")\n'
                        ),
                        "a.txt": "a",
                    },
                )

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(root)

                self.assertIn(
                    name, caught.exception.args[0] + caught.exception.reason
                )

    def test_the_params_that_are_not_reserved_load(self) -> None:
        root = write_files(
            make_tmp(self) / "fine_names",
            {
                "__init__.py": (
                    "from py_bootstrap.params import Param, Params\n\n"
                    'DESCRIPTION = "Fine"\n\n\n'
                    "class Params(Params):\n"
                    '    destination = Param("x")\n'
                    '    forced = Param("x")\n'
                ),
            },
        )

        self.assertEqual(
            set(load(root).params.options()), {"destination", "forced"}
        )


class LoadByIdTestCase(unittest.TestCase):
    def setUp(self) -> None:
        use_domains(self, DOMAIN_ENTRIES)

    def test_a_bootstrap_of_a_domain(self) -> None:
        bootstrap = load("good/entity")

        self.assertEqual(bootstrap.id, "good/entity")
        self.assertEqual(bootstrap.description, "Entity of a domain")
        self.assertEqual(
            bootstrap.root.resolve(),
            (DOMAINS / "tstdom_good" / "entity").resolve(),
        )
        self.assertTrue(issubclass(bootstrap.params, NameParams))
        self.assertEqual(bootstrap.includes, ())

    def test_only_the_domain_of_the_target_is_imported(self) -> None:
        load("good/entity")

        self.assertIn("tstdom_good", sys.modules)
        self.assertNotIn("tstdom_explodes", sys.modules)

    def test_a_bootstrap_with_params_of_the_base_class(self) -> None:
        bootstrap = load("good/other")

        self.assertEqual(bootstrap.params.options(), {})
        self.assertTrue(issubclass(bootstrap.params, Params))

    def test_an_unknown_domain_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError) as caught:
            load("nowhere/entity")

        self.assertEqual(caught.exception.id, "nowhere/entity")

    def test_an_unknown_name_in_a_domain_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError) as caught:
            load("good/nothing")

        self.assertEqual(caught.exception.id, "good/nothing")

    def test_a_reference_that_is_not_an_id_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load("entity")

    def test_a_directory_of_the_working_folder_never_shadows_an_id(
        self,
    ) -> None:
        chdir(self, FIXTURES)

        with self.assertRaises(errors.UnknownBootstrapError):
            load("entity")

    def test_a_name_that_is_not_a_bootstrap_name_is_unknown(self) -> None:
        for name in ("_private", "Camel"):
            with self.subTest(name=name):
                with self.assertRaises(errors.UnknownBootstrapError):
                    load(f"good/{name}")

    def test_a_directory_with_no_descriptor_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load("good/noinit")

    def test_a_descriptor_with_no_description_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            load("good/nodesc")

    def test_a_descriptor_that_raises_is_broken_with_the_reason(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("good/broken")

        self.assertEqual(caught.exception.id, "good/broken")
        self.assertIn("boom", caught.exception.reason)

    def test_a_descriptor_with_no_params_class_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("good/noparams")

        self.assertEqual(caught.exception.id, "good/noparams")

    def test_a_broken_bootstrap_does_not_break_its_siblings(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load("good/broken")

        self.assertEqual(load("good/entity").id, "good/entity")
        self.assertEqual(load("good/other").id, "good/other")

    def test_a_domain_that_cannot_be_imported_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("explodes/anything")

        self.assertEqual(caught.exception.id, "explodes/anything")
        self.assertIn("must not be imported", caught.exception.reason)

    def test_a_broken_domain_does_not_break_the_others(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load("explodes/anything")

        self.assertEqual(load("good/entity").id, "good/entity")


class DomainClaimedTwiceTestCase(unittest.TestCase):
    def test_two_packages_for_one_domain_are_broken_and_named(self) -> None:
        use_domains(self, [("dup", "tstdom_good"), ("dup", "tstdom_other")])

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("dup/entity")

        text = caught.exception.args[0] + caught.exception.reason
        self.assertIn("tstdom_good", text)
        self.assertIn("tstdom_other", text)
        self.assertEqual(caught.exception.id, "dup/entity")


class LoadGapsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        purge_path_modules(self)

    def test_a_reserved_name_inherited_from_a_mixin_is_broken(self) -> None:
        root = write_files(
            make_tmp(self) / "inherits",
            {
                "__init__.py": (
                    "from py_bootstrap.params import Param, Params as Base\n\n"
                    'DESCRIPTION = "Inherits"\n\n\n'
                    "class Mixin(Base):\n"
                    '    dest = Param("x")\n\n\n'
                    "class Params(Mixin): ...\n"
                ),
            },
        )

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(root)

        self.assertIn(
            "dest", caught.exception.args[0] + caught.exception.reason
        )

    def test_a_description_that_is_not_a_string_is_broken(self) -> None:
        for value in ("5", "['a']", "b'bytes'"):
            with self.subTest(description=value):
                root = write_files(
                    make_tmp(self) / "odd",
                    {
                        "__init__.py": (
                            "from py_bootstrap.params import Params as Base\n\n"
                            f"DESCRIPTION = {value}\n\n\n"
                            "class Params(Base): ...\n"
                        ),
                    },
                )

                with self.assertRaises(errors.BrokenBootstrapError):
                    load(root)

    def test_a_descriptor_that_fails_to_import_leaves_no_module(self) -> None:
        before = {n for n in sys.modules if n.startswith("_py_bootstrap_path_")}

        with self.assertRaises(errors.BrokenBootstrapError):
            load(FIXTURES / "broken_raises")

        after = {n for n in sys.modules if n.startswith("_py_bootstrap_path_")}
        self.assertEqual(after, before)

    def test_two_directories_of_one_name_are_two_modules(self) -> None:
        descriptor = (
            "from py_bootstrap.params import Params\n\n"
            'DESCRIPTION = "{}"\n\n\n'
            "class Params(Params): ...\n"
        )
        first = write_files(
            make_tmp(self) / "x", {"__init__.py": descriptor.format("First")}
        )
        second = write_files(
            make_tmp(self) / "x", {"__init__.py": descriptor.format("Second")}
        )

        load(first)
        load(second)

        def modules_of(root: Path) -> list[object]:
            return [
                module
                for module in list(sys.modules.values())
                if getattr(module, "__file__", None)
                == str(root / "__init__.py")
            ]

        self.assertEqual(len(modules_of(first)), 1)
        self.assertEqual(len(modules_of(second)), 1)
        self.assertIsNot(modules_of(first)[0], modules_of(second)[0])


class DomainThatIsAModuleTestCase(unittest.TestCase):
    def test_a_module_that_is_not_a_package_is_broken_and_named(self) -> None:
        patch_entry_points(self, [("x", "json.decoder")])

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("x/thing")

        self.assertEqual(caught.exception.id, "x/thing")
        self.assertIn(
            "json.decoder", caught.exception.args[0] + caught.exception.reason
        )
