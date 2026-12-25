import dataclasses
import os
import pickle
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from py_bootstrap import errors
from py_bootstrap.discovery import (
    Listed,
    canonical_id,
    find_domains,
    is_path,
    list_bootstraps,
    load,
    split_id,
)
from py_bootstrap.params import NameParams, Params
from tests.helpers import (
    DOMAINS,
    FIXTURES,
    chdir,
    forbid_entry_points,
    make_domain_package,
    make_pathless_domain,
    make_tmp,
    make_zip_domain,
    patch_entry_points,
    purge_path_modules,
    use_domains,
    write_bootstrap,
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

    def test_loading_leaves_no_bytecode_beside_the_bootstrap(self) -> None:
        root = write_files(
            make_tmp(self) / "x",
            {
                "__init__.py": (
                    "from py_bootstrap.params import Params\n"
                    "from . import helper\n\n"
                    'DESCRIPTION = "A"\n\n\nclass Params(Params): ...\n'
                ),
                "helper.py": "VALUE = 1\n",
            },
        )

        load(root)

        self.assertEqual(list(root.rglob("__pycache__")), [])

    def test_the_bytecode_switch_is_restored(self) -> None:
        root = write_files(
            make_tmp(self) / "x", {"__init__.py": "raise RuntimeError\n"}
        )
        before = sys.dont_write_bytecode

        with self.assertRaises(errors.BrokenBootstrapError):
            load(root)

        self.assertEqual(sys.dont_write_bytecode, before)
        load(FIXTURES / "entity")
        self.assertEqual(sys.dont_write_bytecode, before)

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
        init = (FIXTURES / "broken_raises" / "__init__.py").resolve()
        self.assertEqual(
            caught.exception.reason,
            f"cannot import {init}: RuntimeError: boom",
        )
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)
        self.assertEqual(str(caught.exception.__cause__), "boom")

    def test_a_descriptor_with_no_params_class_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_no_params")

        self.assertEqual(caught.exception.id, "broken_no_params")
        init = (FIXTURES / "broken_no_params" / "__init__.py").resolve()
        self.assertEqual(caught.exception.reason, f"no Params class in {init}")

    def test_a_descriptor_that_exits_is_broken_like_any_exception(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_exits")

        init = (FIXTURES / "broken_exits" / "__init__.py").resolve()
        self.assertEqual(caught.exception.id, "broken_exits")
        self.assertEqual(
            caught.exception.reason, f"cannot import {init}: SystemExit: 3"
        )
        self.assertIsInstance(caught.exception.__cause__, SystemExit)

    def test_a_descriptor_that_exits_does_not_break_its_neighbour(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load(FIXTURES / "broken_exits")

        self.assertEqual(load(FIXTURES / "entity").id, "entity")

    def test_a_keyboard_interrupt_in_a_descriptor_propagates(self) -> None:
        with self.assertRaises(KeyboardInterrupt):
            load(FIXTURES / "broken_interrupt")

    def test_a_path_in_a_string_that_exits_is_broken_too(self) -> None:
        chdir(self, FIXTURES)

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("./broken_exits")

        self.assertTrue(caught.exception.reason.endswith("SystemExit: 3"))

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
        self.assertEqual(
            caught.exception.reason,
            "cannot import tstdom_good.broken: RuntimeError: boom",
        )
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)
        self.assertEqual(str(caught.exception.__cause__), "boom")

    def test_a_descriptor_with_no_params_class_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("good/noparams")

        self.assertEqual(caught.exception.id, "good/noparams")
        self.assertEqual(
            caught.exception.reason, "no Params class in tstdom_good.noparams"
        )

    def test_a_broken_bootstrap_does_not_break_its_siblings(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load("good/broken")

        self.assertEqual(load("good/entity").id, "good/entity")
        self.assertEqual(load("good/other").id, "good/other")

    def test_a_domain_that_cannot_be_imported_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("explodes/anything")

        self.assertEqual(caught.exception.id, "explodes/anything")
        self.assertEqual(
            caught.exception.reason,
            "cannot import tstdom_explodes: "
            "RuntimeError: the domain must not be imported",
        )
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)

    def test_a_broken_domain_does_not_break_the_others(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load("explodes/anything")

        self.assertEqual(load("good/entity").id, "good/entity")


FINE = (
    "from py_bootstrap.params import Params as B\n"
    'DESCRIPTION = "Fine"\n\n\nclass Params(B): ...\n'
)


class PluginThatExitsTestCase(unittest.TestCase):
    """`sys.exit()` while a plugin is imported breaks that plugin only."""

    def test_a_domain_package_that_exits_is_broken(self) -> None:
        use_domains(self, [("exitdom", "tstdom_exits")])

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("exitdom/anything")

        self.assertEqual(
            caught.exception.reason,
            "cannot import tstdom_exits: SystemExit: 3",
        )
        self.assertIsInstance(caught.exception.__cause__, SystemExit)

    def test_a_bootstrap_that_exits_is_broken_and_its_sibling_loads(
        self,
    ) -> None:
        make_domain_package(
            self,
            "tstdom_leaves",
            {"leaves": "import sys\nsys.exit(3)\n", "fine": FINE},
        )
        use_domains(self, [("leaves", "tstdom_leaves")])

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("leaves/leaves")

        self.assertEqual(caught.exception.id, "leaves/leaves")
        self.assertEqual(
            caught.exception.reason,
            "cannot import tstdom_leaves.leaves: SystemExit: 3",
        )
        self.assertIsInstance(caught.exception.__cause__, SystemExit)
        self.assertEqual(load("leaves/fine").id, "leaves/fine")

    def test_the_reason_of_an_exit_is_the_text_of_its_argument(self) -> None:
        make_domain_package(
            self,
            "tstdom_forms",
            {
                "bare": "import sys\nsys.exit()\n",
                "msg": 'import sys\nsys.exit("msg")\n',
                "num": "import sys\nsys.exit(3)\n",
            },
        )
        use_domains(self, [("forms", "tstdom_forms")])

        reasons = {item.id: item.reason for item in list_bootstraps()}

        self.assertEqual(
            reasons,
            {
                "forms/bare": "cannot import tstdom_forms.bare: SystemExit",
                "forms/msg": "cannot import tstdom_forms.msg: SystemExit: msg",
                "forms/num": "cannot import tstdom_forms.num: SystemExit: 3",
            },
        )

    def test_an_exit_with_no_argument_is_plain_system_exit_in_load(
        self,
    ) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_exit_bare")

        init = (FIXTURES / "broken_exit_bare" / "__init__.py").resolve()
        self.assertEqual(
            caught.exception.reason, f"cannot import {init}: SystemExit"
        )
        self.assertIsInstance(caught.exception.__cause__, SystemExit)

    def test_a_keyboard_interrupt_propagates_from_load(self) -> None:
        make_domain_package(
            self, "tstdom_stop", {"stop": "raise KeyboardInterrupt\n"}
        )
        use_domains(self, [("stop", "tstdom_stop")])

        with self.assertRaises(KeyboardInterrupt):
            load("stop/stop")

    def test_the_list_shows_what_exits_and_keeps_the_good_ones(self) -> None:
        make_domain_package(
            self,
            "tstdom_leaves",
            {"leaves": "import sys\nsys.exit(3)\n", "fine": FINE},
        )
        use_domains(
            self, [("leaves", "tstdom_leaves"), ("exitdom", "tstdom_exits")]
        )

        self.assertEqual(
            list_bootstraps(),
            (
                Listed(
                    "exitdom", "", "cannot import tstdom_exits: SystemExit: 3"
                ),
                Listed("leaves/fine", "Fine", None),
                Listed(
                    "leaves/leaves",
                    "",
                    "cannot import tstdom_leaves.leaves: SystemExit: 3",
                ),
            ),
        )

    def test_a_keyboard_interrupt_propagates_from_the_list(self) -> None:
        make_domain_package(
            self, "tstdom_stop", {"stop": "raise KeyboardInterrupt\n"}
        )
        use_domains(self, [("stop", "tstdom_stop")])

        with self.assertRaises(KeyboardInterrupt):
            list_bootstraps()

    def test_a_domain_that_raises_keyboard_interrupt_propagates(self) -> None:
        root = make_tmp(self)
        write_files(
            root,
            {"tstdom_stopdom/__init__.py": "raise KeyboardInterrupt\n"},
        )
        sys.path.insert(0, str(root))
        self.addCleanup(sys.path.remove, str(root))
        self.addCleanup(sys.modules.pop, "tstdom_stopdom", None)
        patch_entry_points(self, [("stopdom", "tstdom_stopdom")])

        with self.assertRaises(KeyboardInterrupt):
            list_bootstraps()


class DomainInAnArchiveTestCase(unittest.TestCase):
    """A zip archive on `sys.path` holds a domain package.

    That is what a wheel or a `.pyz` put on `sys.path`, a zipapp, a pex or
    a shiv bundle looks like to Python: `package.__path__` is
    `<file>.zip/<package>`, which is no directory, and the tool reads
    bootstraps from directories only.
    """

    def setUp(self) -> None:
        self.archive = make_zip_domain(self, "tstdom_zipped", ["thing"])
        self.reason = (
            f"the domain package is not a directory: "
            f"{self.archive / 'tstdom_zipped'}"
        )

    def test_the_package_is_found_inside_the_archive(self) -> None:
        """Checks the fixture, not the tool: the premise of the others."""
        # Python itself imports it, from a path that is no directory
        import tstdom_zipped  # type: ignore[import-not-found]  # in a zip

        self.assertEqual(
            list(tstdom_zipped.__path__), [str(self.archive / "tstdom_zipped")]
        )
        self.assertFalse(Path(tstdom_zipped.__path__[0]).is_dir())

    def test_the_list_gives_one_broken_entry_by_the_domain_name(self) -> None:
        patch_entry_points(self, [("zipped", "tstdom_zipped")])

        self.assertEqual(
            list_bootstraps(), (Listed("zipped", "", self.reason),)
        )

    def test_load_says_the_domain_is_broken_not_unknown(self) -> None:
        patch_entry_points(self, [("zipped", "tstdom_zipped")])

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("zipped/thing")

        self.assertEqual(caught.exception.id, "zipped/thing")
        self.assertEqual(caught.exception.reason, self.reason)

    def test_the_other_domains_are_still_listed(self) -> None:
        use_domains(
            self, [("good", "tstdom_good"), ("zipped", "tstdom_zipped")]
        )

        listed = {item.id: item for item in list_bootstraps()}

        self.assertEqual(listed["zipped"], Listed("zipped", "", self.reason))
        self.assertIsNone(listed["good/entity"].reason)
        # the archive holds `tstdom_zipped/__init__.py` (empty) and
        # `tstdom_zipped/thing/__init__.py` of this source, a good bootstrap
        # if it were a directory; it is not listed, only the domain is,
        # broken, with the reason of the path of the archive
        source = (
            "from py_bootstrap.params import Params as B\n"
            'DESCRIPTION = "In an archive"\n\n\nclass Params(B): ...\n'
        )
        with zipfile.ZipFile(self.archive) as handle:
            self.assertEqual(
                handle.read("tstdom_zipped/thing/__init__.py").decode(), source
            )
        self.assertNotIn("zipped/thing", listed)
        self.assertEqual(
            listed["zipped"].reason,
            "the domain package is not a directory: "
            f"{self.archive}/tstdom_zipped",
        )


class DomainWithNoPathTestCase(unittest.TestCase):
    def setUp(self) -> None:
        make_pathless_domain(self, "tstdom_nopath")
        patch_entry_points(self, [("dom", "tstdom_nopath")])
        self.reason = "the domain package is not a directory: tstdom_nopath"

    def test_the_list_gives_one_broken_entry_by_the_domain_name(self) -> None:
        self.assertEqual(list_bootstraps(), (Listed("dom", "", self.reason),))

    def test_load_says_the_domain_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load("dom/x")

        self.assertEqual(caught.exception.id, "dom/x")
        self.assertEqual(caught.exception.reason, self.reason)


@unittest.skipUnless(os.name == "posix", "POSIX permissions")
@unittest.skipIf(
    hasattr(os, "geteuid") and os.geteuid() == 0, "root reads anything"
)
class DomainThatCannotBeReadTestCase(unittest.TestCase):
    def setUp(self) -> None:
        make_domain_package(self, "tstdom_locked", {"x": "DESCRIPTION = 'x'\n"})
        import tstdom_locked  # type: ignore[import-not-found]  # made above

        self.directory = Path(tstdom_locked.__path__[0])
        patch_entry_points(self, [("dom", "tstdom_locked")])
        self.addCleanup(os.chmod, self.directory, 0o700)
        os.chmod(self.directory, 0o100)

    def test_the_list_gives_one_broken_entry_by_the_domain_name(self) -> None:
        self.assertEqual(
            list_bootstraps(),
            (
                Listed(
                    "dom",
                    "",
                    f"cannot read {self.directory}: Permission denied",
                ),
            ),
        )

    def test_load_says_the_domain_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            load("dom/x")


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


class ListedTestCase(unittest.TestCase):
    def test_a_listed_is_frozen_data_of_three_fields(self) -> None:
        listed = Listed("a/b", "A thing", None)

        self.assertEqual(
            (listed.id, listed.description, listed.reason),
            ("a/b", "A thing", None),
        )
        self.assertEqual(listed, Listed("a/b", "A thing", None))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            listed.id = "x"  # type: ignore[misc]  # frozen: the test of it

    def test_a_listed_is_picklable(self) -> None:
        listed = Listed("a", "", "why")

        self.assertEqual(pickle.loads(pickle.dumps(listed)), listed)


class ListBootstrapsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

    def by_id(self) -> dict[str, Listed]:
        return {item.id: item for item in list_bootstraps()}

    def test_a_good_bootstrap_has_its_description_and_no_reason(self) -> None:
        listed = self.by_id()["good/entity"]

        self.assertEqual(
            listed, Listed("good/entity", "Entity of a domain", None)
        )

    def test_the_result_is_a_tuple_sorted_by_id(self) -> None:
        use_domains(
            self,
            [
                ("good", "tstdom_good"),
                ("other", "tstdom_other"),
                ("explodes", "tstdom_explodes"),
            ],
        )

        result = list_bootstraps()

        self.assertIsInstance(result, tuple)
        self.assertEqual(
            [item.id for item in result],
            [
                "explodes",
                "good/Camel",
                "good/broken",
                "good/entity",
                "good/noparams",
                "good/other",
                "other/thing",
            ],
        )

    def test_a_candidate_that_is_no_bootstrap_is_skipped_silently(self) -> None:
        ids = set(self.by_id())

        # no __init__.py, private, no DESCRIPTION; `Camel` is listed as
        # broken, because its name is not valid (it has a DESCRIPTION)
        for name in ("noinit", "_private", "nodesc"):
            with self.subTest(name=name):
                self.assertNotIn(f"good/{name}", ids)
        self.assertEqual(
            ids,
            {
                "good/entity",
                "good/other",
                "good/broken",
                "good/noparams",
                "good/Camel",
            },
        )

    def test_a_domain_with_only_a_directory_without_init_gives_nothing(
        self,
    ) -> None:
        use_domains(self, [("empty", "tstdom_empty")])

        self.assertEqual(list_bootstraps(), ())

    def test_a_descriptor_that_raises_is_listed_with_the_reason(self) -> None:
        listed = self.by_id()["good/broken"]

        self.assertEqual(
            listed,
            Listed(
                "good/broken",
                "",
                "cannot import tstdom_good.broken: RuntimeError: boom",
            ),
        )

    def test_a_descriptor_with_no_params_class_is_listed_with_a_reason(
        self,
    ) -> None:
        listed = self.by_id()["good/noparams"]

        self.assertEqual(
            listed,
            Listed(
                "good/noparams", "", "no Params class in tstdom_good.noparams"
            ),
        )

    def test_a_directory_with_an_invalid_name_is_listed_with_a_reason(
        self,
    ) -> None:
        """A bootstrap named `python-library` cannot join a domain: say so
        instead of leaving it out without a word."""
        make_domain_package(
            self,
            "tstdom_names",
            {
                "python-library": 'DESCRIPTION = "A"\n',
                "Upper": 'DESCRIPTION: str = "A"\n',
                "fine": (
                    "from py_bootstrap.params import Params\n\n"
                    'DESCRIPTION = "Fine"\n\n\n'
                    "class Params(Params):\n    pass\n"
                ),
            },
        )
        patch_entry_points(self, [("names", "tstdom_names")])

        listed = {item.id: item for item in list_bootstraps()}

        self.assertEqual(
            sorted(listed),
            ["names/Upper", "names/fine", "names/python-library"],
        )
        self.assertIsNone(listed["names/fine"].reason)
        for name in ("Upper", "python-library"):
            with self.subTest(name=name):
                item = listed[f"names/{name}"]
                self.assertEqual(item.description, "")
                self.assertIn(f"the name {name!r} is not valid", item.reason)
                self.assertIn("lowercase letter", item.reason)

    def test_a_directory_that_is_no_bootstrap_stays_out_of_the_list(
        self,
    ) -> None:
        """No `DESCRIPTION`, a private name or a syntax error is not a
        bootstrap, whatever the name."""
        make_domain_package(
            self,
            "tstdom_helpers",
            {
                "My-Helpers": "X = 1\n",
                "_private-bits": 'DESCRIPTION = "A"\n',
                "Broken-Syntax": "DESCRIPTION = (\n",
            },
        )
        patch_entry_points(self, [("helpers", "tstdom_helpers")])

        self.assertEqual(list_bootstraps(), ())

    def test_a_reserved_param_name_is_listed_with_a_reason(self) -> None:
        domain = make_tmp(self) / "tstdom_reserved"
        write_files(
            domain,
            {
                "__init__.py": "",
                "bad/__init__.py": (
                    "from py_bootstrap.params import Param, Params\n\n"
                    'DESCRIPTION = "Reserved"\n\n\n'
                    "class Params(Params):\n"
                    '    dest = Param("x")\n'
                ),
            },
        )
        sys.path.insert(0, str(domain.parent))
        self.addCleanup(sys.path.remove, str(domain.parent))
        self.addCleanup(sys.modules.pop, "tstdom_reserved", None)
        self.addCleanup(sys.modules.pop, "tstdom_reserved.bad", None)
        patch_entry_points(self, [("res", "tstdom_reserved")])

        result = list_bootstraps()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].id, "res/bad")
        self.assertEqual(result[0].description, "")
        self.assertEqual(
            result[0].reason,
            "reserved names of params: dest in tstdom_reserved.bad",
        )

    def test_a_descriptor_that_raises_before_its_description_is_broken(
        self,
    ) -> None:
        make_domain_package(
            self,
            "tstdom_early",
            {
                "early": 'raise RuntimeError("early boom")\nDESCRIPTION = "x"\n',
                "none": 'raise RuntimeError("no description boom")\n',
            },
        )
        patch_entry_points(self, [("e", "tstdom_early")])

        result = {item.id: item for item in list_bootstraps()}

        self.assertEqual(set(result), {"e/early", "e/none"})
        for item in result.values():
            with self.subTest(id=item.id):
                self.assertEqual(item.description, "")
        self.assertEqual(
            result["e/early"].reason,
            "cannot import tstdom_early.early: RuntimeError: early boom",
        )
        self.assertEqual(
            result["e/none"].reason,
            "cannot import tstdom_early.none: "
            "RuntimeError: no description boom",
        )

    def test_a_description_that_is_not_a_string_is_broken_with_a_reason(
        self,
    ) -> None:
        make_domain_package(
            self,
            "tstdom_int",
            {
                "num": (
                    "from py_bootstrap.params import Params as B\n"
                    "DESCRIPTION = 42\n\n\nclass Params(B): ...\n"
                )
            },
        )
        patch_entry_points(self, [("n", "tstdom_int")])

        result = list_bootstraps()

        self.assertEqual([item.id for item in result], ["n/num"])
        self.assertEqual(result[0].description, "")
        self.assertEqual(
            result[0].reason,
            "DESCRIPTION must be a str, not int in tstdom_int.num",
        )

    def test_an_empty_description_is_a_good_bootstrap(self) -> None:
        make_domain_package(
            self,
            "tstdom_blank",
            {
                "blank": (
                    "from py_bootstrap.params import Params as B\n"
                    'DESCRIPTION = ""\n\n\nclass Params(B): ...\n'
                )
            },
        )
        patch_entry_points(self, [("b", "tstdom_blank")])

        self.assertEqual(list_bootstraps(), (Listed("b/blank", "", None),))

    def test_a_description_is_read_as_written(self) -> None:
        make_domain_package(
            self,
            "tstdom_raw",
            {
                "raw": (
                    "from py_bootstrap.params import Params as B\n"
                    'DESCRIPTION = "  \u00dcn\u00ef \\n"\n\n\n'
                    "class Params(B): ...\n"
                )
            },
        )
        patch_entry_points(self, [("r", "tstdom_raw")])

        self.assertEqual(
            list_bootstraps(), (Listed("r/raw", "  \u00dcn\u00ef \n", None),)
        )

    def test_the_sort_is_by_the_id_as_a_string(self) -> None:
        source = (
            "from py_bootstrap.params import Params as B\n"
            'DESCRIPTION = "x"\n\n\nclass Params(B): ...\n'
        )
        make_domain_package(self, "tstdom_dash", {"a": source})
        make_domain_package(self, "tstdom_plain", {"a": source})
        patch_entry_points(
            self, [("py", "tstdom_plain"), ("py-x", "tstdom_dash")]
        )

        # by (domain, name) "py" would come first; the string order is this
        self.assertEqual(
            [item.id for item in list_bootstraps()], ["py-x/a", "py/a"]
        )

    def test_a_broken_sibling_does_not_hide_the_others(self) -> None:
        by_id = self.by_id()

        self.assertIsNone(by_id["good/entity"].reason)
        self.assertIsNone(by_id["good/other"].reason)
        self.assertEqual(
            by_id["good/other"].description, ("A bootstrap with no params")
        )

    def test_a_domain_that_cannot_be_imported_is_one_entry_by_its_name(
        self,
    ) -> None:
        use_domains(self, [("explodes", "tstdom_explodes")])

        result = list_bootstraps()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].id, "explodes")
        self.assertEqual(result[0].description, "")
        self.assertEqual(
            result[0].reason,
            "cannot import tstdom_explodes: "
            "RuntimeError: the domain must not be imported",
        )

    def test_a_broken_domain_does_not_hide_the_others(self) -> None:
        use_domains(
            self, [("explodes", "tstdom_explodes"), ("good", "tstdom_good")]
        )

        ids = {item.id for item in list_bootstraps()}

        self.assertIn("explodes", ids)
        self.assertIn("good/entity", ids)
        self.assertNotIn("explodes/anything", ids)

    def test_a_domain_that_is_a_module_is_one_entry_naming_it(self) -> None:
        patch_entry_points(self, [("x", "json.decoder")])

        result = list_bootstraps()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].id, "x")
        self.assertEqual(result[0].description, "")
        self.assertIn("json.decoder", result[0].reason or "")

    def test_a_domain_claimed_by_two_packages_is_one_entry_naming_both(
        self,
    ) -> None:
        use_domains(self, [("dup", "tstdom_good"), ("dup", "tstdom_other")])

        result = list_bootstraps()

        self.assertEqual([item.id for item in result], ["dup"])
        self.assertEqual(result[0].description, "")
        self.assertIn("tstdom_good", result[0].reason or "")
        self.assertIn("tstdom_other", result[0].reason or "")

    def test_a_domain_with_no_bootstrap_gives_no_entry(self) -> None:
        use_domains(
            self, [("empty", "tstdom_empty"), ("other", "tstdom_other")]
        )

        self.assertEqual(
            [item.id for item in list_bootstraps()], ["other/thing"]
        )

    def test_no_domain_is_an_empty_tuple(self) -> None:
        patch_entry_points(self, [])

        self.assertEqual(list_bootstraps(), ())

    def test_a_domain_that_fails_in_any_way_is_listed_and_not_raised(
        self,
    ) -> None:
        use_domains(
            self,
            [
                ("explodes", "tstdom_explodes"),
                ("good", "tstdom_good"),
                ("missing", "tstdom_not_installed_anywhere"),
                ("x", "json.decoder"),
            ],
        )

        result = list_bootstraps()

        ids = [item.id for item in result]
        self.assertEqual(ids, sorted(ids))
        by_id = {item.id: item for item in result}
        self.assertEqual(
            by_id["missing"].reason,
            "cannot import tstdom_not_installed_anywhere: "
            "ModuleNotFoundError: "
            "No module named 'tstdom_not_installed_anywhere'",
        )
        self.assertTrue(by_id["x"].reason)


POLICY = (
    "from py_bootstrap.params import Params\n\n"
    'DESCRIPTION = "Policy"\n\n\n'
    "class Params(Params):\n    pass\n"
)


def includer(include: str) -> str:
    return (
        "from py_bootstrap.params import Params\n\n"
        f'DESCRIPTION = "Includer"\nINCLUDES = [{include!r}]\n\n\n'
        "class Params(Params):\n    pass\n"
    )


class ExcludeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)

    def test_the_list_is_read_from_the_descriptor(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            header='EXCLUDE = ["README.md", "docs"]',
        )

        self.assertEqual(load(root).exclude, ("README.md", "docs"))

    def test_a_tuple_is_as_good_as_a_list(self) -> None:
        root = write_bootstrap(
            self, {"a.txt": "a"}, header='EXCLUDE = ("README.md",)'
        )

        self.assertEqual(load(root).exclude, ("README.md",))

    def test_a_descriptor_with_none_excludes_nothing(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})

        self.assertEqual(load(root).exclude, ())

    def test_a_value_that_is_no_list_of_str_is_a_broken_bootstrap(
        self,
    ) -> None:
        for value in ('"README.md"', "[1]", '["a", None]', "{'a'}", "42"):
            with self.subTest(value=value):
                root = write_bootstrap(
                    self, {"a.txt": "a"}, header=f"EXCLUDE = {value}"
                )

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(root)

                self.assertIn(
                    "EXCLUDE must be a list or tuple of str",
                    str(caught.exception),
                )

    def test_a_pattern_that_is_no_relative_path_is_broken(self) -> None:
        for pattern in ("", "/etc/x", "../x", "a/../b", "~/x"):
            with self.subTest(pattern=pattern):
                root = write_bootstrap(
                    self, {"a.txt": "a"}, header=f"EXCLUDE = [{pattern!r}]"
                )

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(root)

                self.assertIn(
                    f"EXCLUDE pattern {pattern!r} must be a relative path",
                    str(caught.exception),
                )


class NextStepsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)

    def test_the_text_is_read_from_the_descriptor(self) -> None:
        root = write_bootstrap(
            self, {"a.txt": "a"}, header='NEXT_STEPS = "Wire @NAME@."'
        )

        self.assertEqual(load(root).next_steps, "Wire @NAME@.")

    def test_a_descriptor_with_none_has_an_empty_text(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})

        self.assertEqual(load(root).next_steps, "")

    def test_a_text_that_is_no_str_is_a_broken_bootstrap(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"}, header="NEXT_STEPS = 42")

        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(root)

        self.assertIn(
            "NEXT_STEPS must be a str, not int", str(caught.exception)
        )

    def test_a_listed_bootstrap_with_a_bad_text_is_broken(self) -> None:
        make_domain_package(
            self,
            "tstdom_steps",
            {
                "num": (
                    "from py_bootstrap.params import Params as B\n"
                    'DESCRIPTION = "Num"\nNEXT_STEPS = 42\n\n\n'
                    "class Params(B): ...\n"
                )
            },
        )
        patch_entry_points(self, [("n", "tstdom_steps")])

        result = list_bootstraps()

        self.assertEqual([item.id for item in result], ["n/num"])
        self.assertEqual(
            result[0].reason,
            "NEXT_STEPS must be a str, not int in tstdom_steps.num",
        )


class KebabIdTestCase(unittest.TestCase):
    """The id of `op_policy` is `dom/op-policy`; both spellings are read."""

    def domain(self, init: str = "", **bootstraps: str) -> None:
        root = make_tmp(self)
        write_files(
            root,
            {
                "tstdom_kebab/__init__.py": init,
                **{
                    f"tstdom_kebab/{name}/__init__.py": source
                    for name, source in bootstraps.items()
                },
            },
        )
        sys.path.insert(0, str(root))
        self.addCleanup(sys.path.remove, str(root))
        for name in (
            "tstdom_kebab",
            *(f"tstdom_kebab.{n}" for n in bootstraps),
        ):
            self.addCleanup(sys.modules.pop, name, None)
        patch_entry_points(self, [("dom", "tstdom_kebab")])

    def test_canonical_id_turns_underscores_of_the_name_into_hyphens(
        self,
    ) -> None:
        self.assertEqual(canonical_id("dom/op_policy"), "dom/op-policy")
        self.assertEqual(canonical_id("dom/op-policy"), "dom/op-policy")
        self.assertEqual(canonical_id("my_dom/a_b_c"), "my_dom/a-b-c")

    def test_canonical_id_leaves_what_is_not_an_id_as_it_is(self) -> None:
        for text in ("op_policy", "./op_policy", "a/b/c_d", "/x_y"):
            with self.subTest(text=text):
                self.assertEqual(canonical_id(text), text)

    def test_both_spellings_load_the_same_bootstrap_by_a_hyphen_id(
        self,
    ) -> None:
        self.domain(op_policy=POLICY)

        for spelling in ("dom/op-policy", "dom/op_policy"):
            with self.subTest(spelling=spelling):
                bootstrap = load(spelling)
                self.assertEqual(bootstrap.id, "dom/op-policy")
                self.assertEqual(bootstrap.root.name, "op_policy")

    def test_list_shows_the_hyphen_id(self) -> None:
        self.domain(op_policy=POLICY)

        self.assertEqual(
            list_bootstraps(), (Listed("dom/op-policy", "Policy", None),)
        )

    def test_an_unknown_name_is_named_by_the_hyphen_id(self) -> None:
        self.domain(op_policy=POLICY)

        with self.assertRaises(errors.UnknownBootstrapError) as raised:
            load("dom/no_such")

        self.assertIn("dom/no-such", str(raised.exception))

    def test_all_names_a_package_and_either_spelling_offers_it(self) -> None:
        for entry in ("op_policy", "op-policy"):
            with self.subTest(entry=entry):
                self.domain(
                    init=f"__all__ = [{entry!r}]\n",
                    op_policy=POLICY,
                    hidden=POLICY,
                )

                self.assertEqual(
                    [item.id for item in list_bootstraps()], ["dom/op-policy"]
                )
                self.assertEqual(load("dom/op-policy").id, "dom/op-policy")
                with self.assertRaises(errors.UnknownBootstrapError):
                    load("dom/hidden")

    def test_an_include_by_either_spelling_is_that_bootstrap(self) -> None:
        for spelling in ("dom/op-policy", "dom/op_policy"):
            with self.subTest(spelling=spelling):
                self.domain(op_policy=POLICY, top=includer(spelling))

                bootstrap = load("dom/top")

                self.assertEqual(
                    [include.id for include in bootstrap.includes],
                    ["dom/op-policy"],
                )

    def test_a_cycle_is_named_by_the_hyphen_ids(self) -> None:
        self.domain(
            one_way=includer("dom/two_way"), two_way=includer("dom/one-way")
        )

        with self.assertRaises(errors.IncludeError) as raised:
            load("dom/one-way")

        self.assertIn(
            "dom/one-way -> dom/two-way -> dom/one-way", str(raised.exception)
        )


class BrokenDeprecatedTestCase(unittest.TestCase):
    """An invalid `deprecated` breaks the bootstrap that declares it."""

    BODIES = {
        "an empty reason of a param": 'stale_marker = Param("x", deprecated="")',
        "a blank reason of a param": 'stale_marker = Param("x", deprecated="  ")',
        "an int reason of a param": 'stale_marker = Param("x", deprecated=5)',
        "an empty reason of a computed": (
            '@computed(deprecated="")\ndef stale_marker(self) -> str:\n    return "v"'
        ),
        "a blank reason of a computed": (
            '@computed(deprecated=" \\t")\ndef stale_marker(self) -> str:\n'
            '    return "v"'
        ),
        "an int reason of a computed": (
            "@computed(deprecated=5)\ndef stale_marker(self) -> str:\n    return 'v'"
        ),
    }

    def setUp(self) -> None:
        purge_path_modules(self)

    def test_a_fixture_with_an_empty_reason_is_broken_and_names_the_param(
        self,
    ) -> None:
        with self.assertRaises(errors.BrokenBootstrapError) as caught:
            load(FIXTURES / "broken_deprecated")

        self.assertEqual(caught.exception.id, "broken_deprecated")
        self.assertIn(
            "stale_marker", caught.exception.args[0] + caught.exception.reason
        )

    def test_an_invalid_reason_is_a_broken_bootstrap_that_names_the_value(
        self,
    ) -> None:
        for label, body in self.BODIES.items():
            with self.subTest(label):
                root = write_bootstrap(self, {"a.txt": "a"}, body)

                with self.assertRaises(errors.BrokenBootstrapError) as caught:
                    load(root)

                self.assertIn(
                    "stale_marker",
                    caught.exception.args[0] + caught.exception.reason,
                )

    def test_a_valid_reason_loads(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            'stale_marker = Param("x", deprecated="use @NEW@")\n'
            '@computed(deprecated="use @NEW@")\n'
            'def old_too(self) -> str:\n    return "v"',
        )

        self.assertEqual(load(root).params.stale_marker.deprecated, "use @NEW@")

    def test_the_list_shows_it_broken_and_its_sibling_fine(self) -> None:
        make_domain_package(
            self,
            "tstdom_deprecated",
            {
                "bad": (
                    "from py_bootstrap.params import Param, Params as B\n"
                    'DESCRIPTION = "Bad"\n\n\n'
                    "class Params(B):\n"
                    '    stale_marker = Param("x", deprecated="")\n'
                ),
                "good": (
                    "from py_bootstrap.params import Param, Params as B\n"
                    'DESCRIPTION = "Good"\n\n\n'
                    "class Params(B):\n"
                    '    stale_marker = Param("x", deprecated="use @NEW@")\n'
                ),
            },
        )
        patch_entry_points(self, [("dep", "tstdom_deprecated")])

        listed = {item.id: item for item in list_bootstraps()}

        self.assertIsNone(listed["dep/good"].reason)
        reason = listed["dep/bad"].reason
        self.assertIsNotNone(reason)
        self.assertIn("stale_marker", reason or "")
