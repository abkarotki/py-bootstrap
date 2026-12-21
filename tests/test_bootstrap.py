import os
import unittest
from pathlib import PurePosixPath

from py_bootstrap.bootstrap import (
    SYSTEM_NAMES,
    Bootstrap,
    SourceFile,
    collect_files,
    compose_params,
    is_system_name,
    is_template,
)
from py_bootstrap.errors import BootstrapError
from py_bootstrap.params import NameParams, Param, Params
from tests.helpers import make_tmp, write_files


class IsTemplateTestCase(unittest.TestCase):
    def test_only_a_name_ending_in_tmpl_is_a_template(self) -> None:
        cases = {
            "a.txt.tmpl": True,
            "dir/a.txt.tmpl": True,
            "x.tmpl.tmpl": True,
            "a.txt": False,
            "a.tmpl/b.txt": False,
            "a.tmpl.txt": False,
            "tmpl": False,
        }

        for path, expected in cases.items():
            with self.subTest(path=path):
                self.assertEqual(is_template(PurePosixPath(path)), expected)


class CollectFilesTestCase(unittest.TestCase):
    def bootstrap(self, files: dict[str, str | bytes]) -> Bootstrap:
        root = write_files(make_tmp(self) / "entity", files)
        return Bootstrap(id="x/entity", root=root, description="An entity")

    def test_every_file_by_its_path_as_written(self) -> None:
        bootstrap = self.bootstrap(
            {
                "__init__.py": "DESCRIPTION = 'x'\n",
                "dot-gitignore": ".venv\n",
                "@PYTHON_NAME@/__init__.py.tmpl": "x\n",
                "docs/readme.md": "r\n",
            }
        )

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("dot-gitignore"),
                PurePosixPath("@PYTHON_NAME@/__init__.py.tmpl"),
                PurePosixPath("docs/readme.md"),
            },
        )

    def test_a_file_knows_its_source_and_its_owner(self) -> None:
        bootstrap = self.bootstrap({"__init__.py": "", "docs/readme.md": "r\n"})

        source = collect_files(bootstrap)[PurePosixPath("docs/readme.md")]

        self.assertIsInstance(source, SourceFile)
        self.assertEqual(source.path, PurePosixPath("docs/readme.md"))
        self.assertEqual(source.source, bootstrap.root / "docs" / "readme.md")
        self.assertEqual(source.owner, "x/entity")
        self.assertEqual(source.source.read_text(), "r\n")

    def test_the_descriptor_at_the_root_is_not_a_file(self) -> None:
        bootstrap = self.bootstrap({"__init__.py": "", "a.txt": "a"})

        self.assertNotIn(PurePosixPath("__init__.py"), collect_files(bootstrap))

    def test_a_nested_init_is_a_file(self) -> None:
        bootstrap = self.bootstrap(
            {"__init__.py": "", "pkg/__init__.py": "", "pkg/a.py": ""}
        )

        self.assertEqual(
            set(collect_files(bootstrap)),
            {PurePosixPath("pkg/__init__.py"), PurePosixPath("pkg/a.py")},
        )

    def test_a_pycache_is_left_out_wherever_it_is(self) -> None:
        bootstrap = self.bootstrap(
            {
                "__init__.py": "",
                "__pycache__/__init__.cpython-313.pyc": b"\x00",
                "pkg/__pycache__/a.cpython-313.pyc": b"\x00",
                "pkg/a.py": "",
            }
        )

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("pkg/a.py")}
        )

    def test_a_directory_with_no_file_is_not_an_entry(self) -> None:
        bootstrap = self.bootstrap({"__init__.py": "", "a.txt": "a"})
        (bootstrap.root / "empty").mkdir()

        self.assertEqual(
            set(collect_files(bootstrap)), {PurePosixPath("a.txt")}
        )


class CollectFilesSymlinkTestCase(unittest.TestCase):
    def bootstrap(self, files: dict[str, str | bytes]) -> Bootstrap:
        root = write_files(
            make_tmp(self) / "entity", {"__init__.py": "", **files}
        )
        return Bootstrap(id="x/entity", root=root, description="An entity")

    def test_a_symlink_to_a_file_is_that_file(self) -> None:
        bootstrap = self.bootstrap({"real.txt": "content\n"})
        os.symlink("real.txt", bootstrap.root / "alias.txt")
        outside = make_tmp(self) / "outside.txt"
        outside.write_text("outer\n")
        os.symlink(outside, bootstrap.root / "far.txt")

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("real.txt"),
                PurePosixPath("alias.txt"),
                PurePosixPath("far.txt"),
            },
        )
        self.assertEqual(
            files[PurePosixPath("alias.txt")].source.read_text(), "content\n"
        )
        self.assertEqual(
            files[PurePosixPath("far.txt")].source.read_text(), "outer\n"
        )

    def test_a_symlink_to_a_directory_is_an_error_naming_its_path(self) -> None:
        bootstrap = self.bootstrap({"docs/a.md": "a\n"})
        os.symlink("docs", bootstrap.root / "linked-docs")

        with self.assertRaises(BootstrapError) as caught:
            collect_files(bootstrap)

        self.assertIn("linked-docs", str(caught.exception))

    def test_a_nested_symlink_to_a_directory_is_an_error_too(self) -> None:
        bootstrap = self.bootstrap({"docs/a.md": "a\n", "pkg/b.md": "b\n"})
        os.symlink(make_tmp(self), bootstrap.root / "pkg" / "outside-dir")

        with self.assertRaises(BootstrapError) as caught:
            collect_files(bootstrap)

        self.assertIn("outside-dir", str(caught.exception))

    def test_a_broken_symlink_is_an_error_naming_its_path(self) -> None:
        bootstrap = self.bootstrap({"a.txt": "a\n"})
        os.symlink("missing.txt", bootstrap.root / "dangling.txt")

        with self.assertRaises(BootstrapError) as caught:
            collect_files(bootstrap)

        self.assertIn("dangling.txt", str(caught.exception))


class ComposeParamsTestCase(unittest.TestCase):
    def test_with_no_includes_and_no_domain_it_is_the_own_class(self) -> None:
        class Own(NameParams):
            extra = Param("x")

        bootstrap = Bootstrap(
            id="x/entity",
            root=make_tmp(self),
            description="An entity",
            params=Own,
        )

        composed = compose_params(bootstrap)

        self.assertIs(composed, Own)
        self.assertEqual(set(composed.options()), {"name", "extra"})

    def test_the_default_class_is_the_base(self) -> None:
        bootstrap = Bootstrap(
            id="x/y", root=make_tmp(self), description="Nothing"
        )

        self.assertIs(compose_params(bootstrap), Params)


SYSTEM = [
    ".DS_Store",
    ".AppleDouble",
    ".Spotlight-V100",
    "__MACOSX",
    "Thumbs.db",
    "desktop.ini",
    "$RECYCLE.BIN",
    "System Volume Information",
    ".directory",
    "._x",
    "._",
    ".trash-1000",
    ".Trash-1000",
    ".trash-",
    "THUMBS.DB",
    "Desktop.INI",
    ".ds_store",
    "system volume information",
]
NOT_SYSTEM = [
    ".git",
    ".idea",
    ".gitignore",
    "dot-gitignore.tmpl",
    ".environment",
    "trash",
    ".trash",
    "a._b",
    "__init__.py",
    "x.py",
]


class IsSystemNameTestCase(unittest.TestCase):
    def test_the_names_of_an_os_are_system_names(self) -> None:
        for name in SYSTEM:
            with self.subTest(name=name):
                self.assertTrue(is_system_name(name))

    def test_every_name_of_the_table_is_one_in_any_case(self) -> None:
        for name in SYSTEM_NAMES:
            for variant in (name, name.upper(), name.title()):
                with self.subTest(name=variant):
                    self.assertTrue(is_system_name(variant))

    def test_the_names_of_the_tools_and_lookalikes_are_not(self) -> None:
        for name in NOT_SYSTEM:
            with self.subTest(name=name):
                self.assertFalse(is_system_name(name))

    def test_the_table_is_casefolded_frozen_and_has_the_listed_names(
        self,
    ) -> None:
        self.assertIsInstance(SYSTEM_NAMES, frozenset)
        self.assertEqual(SYSTEM_NAMES, {n.casefold() for n in SYSTEM_NAMES})
        self.assertLessEqual(
            {
                ".ds_store",
                ".appledouble",
                ".spotlight-v100",
                "__macosx",
                "thumbs.db",
                "desktop.ini",
                "$recycle.bin",
                "system volume information",
                ".directory",
            },
            SYSTEM_NAMES,
        )


class CollectFilesSkipTestCase(unittest.TestCase):
    def bootstrap(self, files: dict[str, str]) -> Bootstrap:
        root = write_files(
            make_tmp(self) / "entity", {"__init__.py": "", **files}
        )
        return Bootstrap(id="x/entity", root=root, description="An entity")

    def test_system_files_and_directories_are_left_out_at_any_depth(
        self,
    ) -> None:
        bootstrap = self.bootstrap(
            {
                "keep.txt": "k",
                "pkg/keep.txt": "k",
                ".DS_Store": "s",
                "pkg/Thumbs.db": "s",
                "other/THUMBS.DB": "s",
                "._keep.txt": "s",
                "__MACOSX/keep.txt": "s",
                "pkg/.trash-1000/a": "s",
                ".git/config": "kept",
            }
        )

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("keep.txt"),
                PurePosixPath("pkg/keep.txt"),
                PurePosixPath(".git/config"),
            },
        )

    def test_the_descriptor_is_kept_on_request_only(self) -> None:
        bootstrap = self.bootstrap(
            {"a.txt": "a", "pkg/__init__.py": "", "__pycache__/x.pyc": "c"}
        )

        plain = collect_files(bootstrap)
        with_descriptor = collect_files(bootstrap, with_descriptor=True)

        self.assertEqual(
            set(plain),
            {PurePosixPath("a.txt"), PurePosixPath("pkg/__init__.py")},
        )
        self.assertEqual(
            set(with_descriptor),
            {
                PurePosixPath("__init__.py"),
                PurePosixPath("a.txt"),
                PurePosixPath("pkg/__init__.py"),
            },
        )
        self.assertEqual(
            with_descriptor[PurePosixPath("__init__.py")].source,
            bootstrap.root / "__init__.py",
        )

    def test_with_the_descriptor_system_names_are_still_left_out(self) -> None:
        bootstrap = self.bootstrap({".DS_Store": "s", "a.txt": "a"})

        files = collect_files(bootstrap, with_descriptor=True)

        self.assertEqual(
            set(files),
            {PurePosixPath("__init__.py"), PurePosixPath("a.txt")},
        )
