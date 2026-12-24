import dataclasses
import os
import unittest
from pathlib import PurePosixPath

from py_bootstrap.bootstrap import (
    SYSTEM_NAMES,
    Bootstrap,
    SourceFile,
    collect_files,
    collect_next_steps,
    compose_params,
    is_system_name,
    is_template,
    unmatched_excludes,
)
from py_bootstrap.errors import (
    BootstrapError,
    BrokenBootstrapError,
    IncludeError,
)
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


def make(
    test: unittest.TestCase,
    name: str,
    files: dict[str, str | bytes] | None = None,
    *,
    params: type[Params] = Params,
    domain_params: type[Params] | None = None,
    includes: tuple[Bootstrap, ...] = (),
) -> Bootstrap:
    """A bootstrap `x/<name>` on disk with `files`, in its own directory."""
    root = write_files(
        make_tmp(test) / name, {"__init__.py": "", **(files or {})}
    )
    return Bootstrap(
        id=f"x/{name}",
        root=root,
        description=name,
        params=params,
        domain_params=domain_params,
        includes=includes,
    )


class ComposeIncludesTestCase(unittest.TestCase):
    def test_the_own_class_wins_over_an_include(self) -> None:
        class Own(Params):
            color = Param("own")

        class Included(Params):
            color = Param("included")
            size = Param("big")

        bootstrap = make(
            self, "a", params=Own, includes=(make(self, "b", params=Included),)
        )

        composed = compose_params(bootstrap)

        self.assertTrue(issubclass(composed, Own))
        self.assertTrue(issubclass(composed, Included))
        self.assertEqual(composed().color, "own")
        self.assertEqual(composed().size, "big")

    def test_the_first_include_wins_over_the_next(self) -> None:
        class First(Params):
            color = Param("first")

        class Second(Params):
            color = Param("second")
            size = Param("big")

        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", params=First),
                make(self, "c", params=Second),
            ),
        )

        composed = compose_params(bootstrap)

        self.assertEqual(composed().color, "first")
        self.assertEqual(composed().size, "big")

    def test_the_includes_of_an_include_are_composed_too(self) -> None:
        class Deep(Params):
            deep = Param("d")

        class Middle(Params):
            middle = Param("m")

        bottom = make(self, "c", params=Deep)
        middle = make(self, "b", params=Middle, includes=(bottom,))
        top = make(self, "a", includes=(middle,))

        composed = compose_params(top)

        self.assertEqual(set(composed.options()), {"deep", "middle"})

    def test_the_domain_class_comes_last_and_the_rest_win_over_it(
        self,
    ) -> None:
        class Domain(Params):
            color = Param("domain")
            region = Param("eu")

        class Own(Params):
            color = Param("own")

        bootstrap = make(self, "a", params=Own, domain_params=Domain)

        composed = compose_params(bootstrap)

        self.assertEqual(composed().color, "own")
        self.assertEqual(composed().region, "eu")

    def test_an_include_wins_over_the_domain_class_of_the_includer(
        self,
    ) -> None:
        class Domain(Params):
            color = Param("domain")

        class Included(Params):
            color = Param("included")

        bootstrap = make(
            self,
            "a",
            domain_params=Domain,
            includes=(make(self, "b", params=Included),),
        )

        self.assertEqual(compose_params(bootstrap)().color, "included")

    def test_the_domain_class_of_an_include_comes_along_with_it(self) -> None:
        class Domain(Params):
            region = Param("eu")

        included = make(self, "b", domain_params=Domain)
        bootstrap = make(self, "a", includes=(included,))

        composed = compose_params(bootstrap)

        self.assertIn("region", composed.options())
        self.assertEqual(composed().region, "eu")

    def test_a_class_that_another_inherits_is_dropped(self) -> None:
        class Base(Params):
            base = Param("b")

        class Child(Base):
            child = Param("c")

        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", params=Base),
                make(self, "c", params=Child),
            ),
        )

        composed = compose_params(bootstrap)

        self.assertTrue(issubclass(composed, Child))
        self.assertEqual(set(composed.options()), {"base", "child"})

    def test_a_base_of_the_own_class_that_an_include_lists_is_dropped(
        self,
    ) -> None:
        class Base(Params):
            base = Param("b")

        class Own(Base):
            color = Param("own")

        class Other(Params):
            other = Param("o")

        class Sub(Other, Base): ...

        # bases (Own, Base, Sub): Base before Sub, but Sub inherits Base
        bootstrap = make(
            self,
            "a",
            params=Own,
            includes=(
                make(self, "b", params=Base),
                make(self, "c", params=Sub),
            ),
        )

        composed = compose_params(bootstrap)

        self.assertTrue(issubclass(composed, Own))
        self.assertTrue(issubclass(composed, Sub))
        self.assertEqual(set(composed.options()), {"base", "color", "other"})

    def test_the_domain_class_of_the_first_include_wins_over_the_next_one(
        self,
    ) -> None:
        class Domain(Params):
            color = Param("db")

        class Second(Params):
            color = Param("c")

        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", domain_params=Domain),
                make(self, "c", params=Second),
            ),
        )

        self.assertEqual(compose_params(bootstrap)().color, "db")

    def test_a_conflict_of_the_bases_is_broken_and_names_the_ids(self) -> None:
        class One(Params):
            one = Param("1")

        class Two(Params):
            two = Param("2")

        class AB(One, Two): ...

        class BA(Two, One): ...

        bootstrap = make(
            self,
            "a",
            includes=(make(self, "b", params=AB), make(self, "c", params=BA)),
        )

        with self.assertRaises(BrokenBootstrapError) as caught:
            compose_params(bootstrap)

        message = str(caught.exception)
        for name in ("x/a", "x/b", "x/c"):
            self.assertIn(name, message)
        self.assertEqual(caught.exception.id, "x/a")


class ConflictNamesTestCase(unittest.TestCase):
    def test_only_the_includes_in_the_conflict_are_named(self) -> None:
        class One(Params):
            one = Param("1")

        class Two(Params):
            two = Param("2")

        class AB(One, Two): ...

        class BA(Two, One): ...

        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "x", params=AB),
                make(self, "y", params=BA),
                make(self, "z"),
            ),
        )

        with self.assertRaises(BrokenBootstrapError) as caught:
            compose_params(bootstrap)

        message = str(caught.exception)
        for name in ("x/a", "x/x", "x/y"):
            self.assertIn(name, message)
        self.assertNotIn("x/z", message)

    def test_the_includer_is_named_though_its_class_takes_no_part(
        self,
    ) -> None:
        class One(Params):
            one = Param("1")

        class Two(Params):
            two = Param("2")

        class AB(One, Two): ...

        class BA(Two, One): ...

        bootstrap = make(
            self,
            "a",
            includes=(make(self, "x", params=AB), make(self, "y", params=BA)),
        )

        with self.assertRaises(BrokenBootstrapError) as caught:
            compose_params(bootstrap)

        # the reason alone, without the prefix of the message
        self.assertIn("x/a", caught.exception.reason)
        self.assertIn("x/x", caught.exception.reason)


class NestedComposeTestCase(unittest.TestCase):
    """`effective(b)` is built recursively: an include comes as its own
    composed class, so what it overrides stays overridden."""

    def test_a_diamond_keeps_the_override_of_an_include(self) -> None:
        class Kit(Params):
            python = Param("3.13")

        class Application(Params):
            python = Param("3.14")

        kit = make(self, "kit", params=Kit)
        library = make(self, "library", includes=(kit,))
        application = make(
            self, "application", params=Application, includes=(kit,)
        )
        mine = make(self, "mine", includes=(library, application))

        composed = compose_params(mine)

        self.assertEqual(compose_params(application)().python, "3.14")
        self.assertEqual(composed().python, "3.14")

    def test_a_shared_domain_class_keeps_the_override_of_an_include(
        self,
    ) -> None:
        class Domain(Params):
            python = Param("3.13")

        class Second(Params):
            python = Param("3.14")

        first = make(self, "i1", domain_params=Domain)
        second = make(self, "i2", params=Second, domain_params=Domain)
        app = make(self, "app", includes=(first, second))

        self.assertEqual(compose_params(app)().python, "3.14")

    def test_two_includes_that_order_two_classes_oppositely_are_broken(
        self,
    ) -> None:
        class X(Params):
            x = Param("x")

        class Y(Params):
            y = Param("y")

        xy = make(
            self,
            "xy",
            includes=(make(self, "x1", params=X), make(self, "y1", params=Y)),
        )
        yx = make(
            self,
            "yx",
            includes=(make(self, "y2", params=Y), make(self, "x2", params=X)),
        )
        mine = make(self, "mine", includes=(xy, yx))

        with self.assertRaises(BrokenBootstrapError) as caught:
            compose_params(mine)

        self.assertEqual(caught.exception.id, "x/mine")
        self.assertIn("x/mine", caught.exception.reason)


class ForeignParamsTestCase(unittest.TestCase):
    def test_an_init_subclass_that_raises_is_a_broken_bootstrap(self) -> None:
        class Picky(Params):
            def __init_subclass__(cls, **kwargs: object) -> None:
                super().__init_subclass__(**kwargs)
                if len(cls.__bases__) > 1:
                    raise ValueError("picky about the bases")

        class Own(Picky):
            own = Param("o")

        class Other(Params):
            other = Param("p")

        bootstrap = make(
            self, "a", params=Own, includes=(make(self, "b", params=Other),)
        )

        with self.assertRaises(BrokenBootstrapError) as caught:
            compose_params(bootstrap)

        self.assertEqual(caught.exception.id, "x/a")
        self.assertIn("picky about the bases", str(caught.exception))


def steps(bootstrap: Bootstrap, text: str) -> Bootstrap:
    return dataclasses.replace(bootstrap, next_steps=text)


def excluding(bootstrap: Bootstrap, *patterns: str) -> Bootstrap:
    return dataclasses.replace(bootstrap, exclude=patterns)


FILES = {
    "README.md": "r",
    "a.txt": "a",
    "docs/guide.md": "g",
    "docs/deep/more.md": "m",
    "notes.md.tmpl": "n",
}


def left(bootstrap: Bootstrap) -> list[str]:
    return [path.as_posix() for path in collect_files(bootstrap)]


class ExcludeTestCase(unittest.TestCase):
    def test_a_bootstrap_with_none_leaves_every_file(self) -> None:
        self.assertEqual(len(left(make(self, "a", FILES))), 5)

    def test_an_exact_path_leaves_that_file_out(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "README.md")

        self.assertEqual(
            left(bootstrap),
            ["a.txt", "docs/deep/more.md", "docs/guide.md", "notes.md.tmpl"],
        )

    def test_a_glob_is_anchored_at_the_root(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "*.md")

        self.assertEqual(
            left(bootstrap),
            ["a.txt", "docs/deep/more.md", "docs/guide.md", "notes.md.tmpl"],
        )

    def test_a_recursive_glob_reaches_every_depth(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "**/*.md")

        self.assertEqual(left(bootstrap), ["a.txt", "notes.md.tmpl"])

    def test_a_directory_leaves_everything_under_it_out(self) -> None:
        for pattern in ("docs", "docs/**"):
            with self.subTest(pattern=pattern):
                bootstrap = excluding(make(self, "a", FILES), pattern)

                self.assertEqual(
                    left(bootstrap), ["README.md", "a.txt", "notes.md.tmpl"]
                )

    def test_the_path_is_as_the_bootstrap_holds_it(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "notes.md")

        self.assertEqual(len(left(bootstrap)), 5)
        bootstrap = excluding(make(self, "a", FILES), "notes.md.tmpl")
        self.assertNotIn("notes.md.tmpl", left(bootstrap))

    def test_several_patterns_all_apply(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "README.md", "docs")

        self.assertEqual(left(bootstrap), ["a.txt", "notes.md.tmpl"])

    def test_the_descriptor_walk_keeps_every_file(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "README.md", "docs")

        files = collect_files(bootstrap, with_descriptor=True)

        self.assertEqual(len(files), 6)
        self.assertIn(PurePosixPath("README.md"), files)

    def test_an_include_leaves_out_by_its_own_list(self) -> None:
        included = excluding(
            make(self, "b", {"b.txt": "b", "x.md": "x"}), "x.md"
        )
        bootstrap = make(self, "a", {"a.txt": "a"}, includes=(included,))

        self.assertEqual(left(bootstrap), ["a.txt", "b.txt"])

    def test_the_list_of_the_includer_does_not_reach_an_include(self) -> None:
        included = make(self, "b", {"b.txt": "b", "x.md": "x"})
        bootstrap = excluding(
            make(self, "a", {"a.txt": "a", "y.md": "y"}, includes=(included,)),
            "*.md",
        )

        self.assertEqual(left(bootstrap), ["a.txt", "b.txt", "x.md"])

    def test_a_list_that_matches_no_file_is_found_by_unmatched(self) -> None:
        bootstrap = excluding(
            make(self, "a", FILES), "README.md", "nope.md", "gone/**"
        )

        self.assertEqual(unmatched_excludes(bootstrap), ("nope.md", "gone/**"))

    def test_a_pattern_of_a_file_already_left_out_is_matched(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "README.md", "docs")

        self.assertEqual(unmatched_excludes(bootstrap), ())

    def test_the_descriptor_is_no_match_of_a_pattern(self) -> None:
        bootstrap = excluding(make(self, "a", FILES), "__init__.py")

        self.assertEqual(unmatched_excludes(bootstrap), ("__init__.py",))


class CollectNextStepsTestCase(unittest.TestCase):
    def test_a_bootstrap_with_none_has_no_steps(self) -> None:
        self.assertEqual(collect_next_steps(make(self, "a")), [])

    def test_the_own_text_comes_with_its_id(self) -> None:
        bootstrap = steps(make(self, "a"), "Wire it.")

        self.assertEqual(collect_next_steps(bootstrap), [("x/a", "Wire it.")])

    def test_the_text_is_stripped_and_an_empty_one_is_dropped(self) -> None:
        bootstrap = steps(
            make(self, "a", includes=(steps(make(self, "b"), " \n\n "),)),
            "\n  Wire it.\n\n",
        )

        self.assertEqual(collect_next_steps(bootstrap), [("x/a", "Wire it.")])

    def test_the_includer_comes_first_then_the_includes_in_order(self) -> None:
        first = steps(make(self, "b"), "B")
        second = steps(make(self, "c"), "C")
        bootstrap = steps(make(self, "a", includes=(first, second)), "A")

        self.assertEqual(
            collect_next_steps(bootstrap),
            [("x/a", "A"), ("x/b", "B"), ("x/c", "C")],
        )

    def test_the_includes_of_an_include_follow_it_depth_first(self) -> None:
        deep = steps(make(self, "d"), "D")
        first = steps(make(self, "b", includes=(deep,)), "B")
        second = steps(make(self, "c"), "C")
        bootstrap = steps(make(self, "a", includes=(first, second)), "A")

        self.assertEqual(
            [name for name, _ in collect_next_steps(bootstrap)],
            ["x/a", "x/b", "x/d", "x/c"],
        )

    def test_an_include_reached_twice_is_told_once(self) -> None:
        shared = steps(make(self, "d"), "D")
        first = steps(make(self, "b", includes=(shared,)), "B")
        second = steps(make(self, "c", includes=(shared,)), "C")
        bootstrap = make(self, "a", includes=(first, second))

        self.assertEqual(
            [name for name, _ in collect_next_steps(bootstrap)],
            ["x/b", "x/d", "x/c"],
        )


class CollectIncludedFilesTestCase(unittest.TestCase):
    def test_the_merged_files_are_sorted_by_path(self) -> None:
        bootstrap = make(
            self,
            "a",
            {"m.txt": "m", "z.txt": "z", "dir/own.txt": "o"},
            includes=(
                make(self, "b", {"a.txt": "a", "dir/inc.txt": "i", "zz": "z"}),
            ),
        )

        files = collect_files(bootstrap)

        self.assertEqual(list(files), sorted(files))
        self.assertEqual(len(files), 6)

    def test_the_files_of_the_includes_come_in_with_their_owner(self) -> None:
        included = make(self, "b", {"b.txt": "b", "dir/c.txt": "c"})
        bootstrap = make(self, "a", {"a.txt": "a"}, includes=(included,))

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("a.txt"),
                PurePosixPath("b.txt"),
                PurePosixPath("dir/c.txt"),
            },
        )
        self.assertEqual(files[PurePosixPath("a.txt")].owner, "x/a")
        self.assertEqual(files[PurePosixPath("b.txt")].owner, "x/b")
        self.assertEqual(
            files[PurePosixPath("b.txt")].source, included.root / "b.txt"
        )

    def test_the_files_of_the_includes_of_an_include_come_in(self) -> None:
        bottom = make(self, "c", {"c.txt": "c"})
        middle = make(self, "b", {"b.txt": "b"}, includes=(bottom,))
        top = make(self, "a", {"a.txt": "a"}, includes=(middle,))

        files = collect_files(top)

        self.assertEqual(
            {str(path): file.owner for path, file in files.items()},
            {"a.txt": "x/a", "b.txt": "x/b", "c.txt": "x/c"},
        )

    def test_a_file_of_the_bootstrap_wins_over_an_included_one(self) -> None:
        included = make(self, "b", {"same.txt": "included"})
        bootstrap = make(self, "a", {"same.txt": "own"}, includes=(included,))

        file = collect_files(bootstrap)[PurePosixPath("same.txt")]

        self.assertEqual(file.owner, "x/a")
        self.assertEqual(file.source, bootstrap.root / "same.txt")

    def test_a_file_of_an_include_wins_over_that_of_its_own_include(
        self,
    ) -> None:
        bottom = make(self, "c", {"same.txt": "bottom"})
        middle = make(self, "b", {"same.txt": "middle"}, includes=(bottom,))
        top = make(self, "a", includes=(middle,))

        file = collect_files(top)[PurePosixPath("same.txt")]

        self.assertEqual(file.owner, "x/b")

    def test_two_includes_with_one_path_are_a_clash(self) -> None:
        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", {"dir/same.txt": "b"}),
                make(self, "c", {"dir/same.txt": "c"}),
            ),
        )

        with self.assertRaises(IncludeError) as caught:
            collect_files(bootstrap)

        message = str(caught.exception)
        self.assertIn("x/b", message)
        self.assertIn("x/c", message)
        self.assertIn("dir/same.txt", message)
        self.assertEqual(caught.exception.path, PurePosixPath("dir/same.txt"))
        self.assertEqual(
            caught.exception.args[1], PurePosixPath("dir/same.txt")
        )

    def test_a_clash_deeper_names_the_owners_not_the_includes(self) -> None:
        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", includes=(make(self, "d", {"s.txt": "d"}),)),
                make(self, "c", {"s.txt": "c"}),
            ),
        )

        with self.assertRaises(IncludeError) as caught:
            collect_files(bootstrap)

        message = str(caught.exception)
        self.assertIn("x/d", message)
        self.assertIn("x/c", message)
        self.assertNotIn("x/b", message)

    def test_a_diamond_with_an_override_is_a_clash(self) -> None:
        shared = make(self, "d", {"shared.txt": "d"})
        overriding = make(self, "b", {"shared.txt": "b"}, includes=(shared,))
        plain = make(self, "c", includes=(shared,))

        with self.assertRaises(IncludeError):
            collect_files(make(self, "a", includes=(overriding, plain)))
        settled = collect_files(
            make(self, "a", {"shared.txt": "a"}, includes=(overriding, plain))
        )

        self.assertEqual(settled[PurePosixPath("shared.txt")].owner, "x/a")

    def test_a_file_of_the_includer_resolves_a_clash(self) -> None:
        bootstrap = make(
            self,
            "a",
            {"same.txt": "own"},
            includes=(
                make(self, "b", {"same.txt": "b"}),
                make(self, "c", {"same.txt": "c"}),
            ),
        )

        file = collect_files(bootstrap)[PurePosixPath("same.txt")]

        self.assertEqual(file.owner, "x/a")

    def test_one_file_along_two_ways_is_no_clash(self) -> None:
        shared = make(self, "d", {"shared.txt": "d"})
        bootstrap = make(
            self,
            "a",
            includes=(
                make(self, "b", {"b.txt": "b"}, includes=(shared,)),
                make(self, "c", {"c.txt": "c"}, includes=(shared,)),
            ),
        )

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("b.txt"),
                PurePosixPath("c.txt"),
                PurePosixPath("shared.txt"),
            },
        )
        self.assertEqual(files[PurePosixPath("shared.txt")].owner, "x/d")

    def test_the_root_descriptor_of_an_include_is_never_a_file(self) -> None:
        included = make(self, "b", {"pkg/__init__.py": "n", "b.txt": "b"})
        bootstrap = make(self, "a", includes=(included,))

        files = collect_files(bootstrap)

        self.assertEqual(
            set(files),
            {PurePosixPath("pkg/__init__.py"), PurePosixPath("b.txt")},
        )

    def test_with_the_descriptor_the_bootstrap_alone_is_walked(self) -> None:
        included = make(self, "b", {"b.txt": "b"})
        bootstrap = make(self, "a", {"a.txt": "a"}, includes=(included,))

        files = collect_files(bootstrap, with_descriptor=True)

        self.assertEqual(
            set(files),
            {
                PurePosixPath("__init__.py"),
                PurePosixPath("a.txt"),
            },
        )
        self.assertEqual(
            files[PurePosixPath("__init__.py")].source,
            bootstrap.root / "__init__.py",
        )
