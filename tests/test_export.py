import dataclasses
import os
import unittest
from pathlib import Path

import py_bootstrap
from py_bootstrap import errors
from py_bootstrap.discovery import load
from py_bootstrap.export import export, export_bootstrap
from tests.helpers import (
    chdir,
    forbid_entry_points,
    make_domain_package,
    make_tmp,
    patch_entry_points,
    use_domains,
    write_bootstrap,
    write_files,
)


def tree(root: Path) -> dict[str, bytes]:
    """Every file under `root`: its posix path to its bytes."""
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class ExportCopyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"

    def test_every_file_is_copied_as_it_is(self) -> None:
        root = write_bootstrap(
            self,
            {
                "@NAME@.py.tmpl": "class @NAME@: ...\n",
                "dot-gitignore": ".venv\n",
                "@NAME@.py": "plain\n",
                "docs/notes.txt.tmpl": "@NAME@ and @@\n",
                "pkg/__init__.py": "# nested\n",
                "bin/data.bin": b"\x00\xff\r\n\x01",
            },
        )

        export(root, self.dest)

        self.assertEqual(
            tree(self.dest),
            {
                "__init__.py": (root / "__init__.py").read_bytes(),
                "@NAME@.py.tmpl": b"class @NAME@: ...\n",
                "dot-gitignore": b".venv\n",
                "@NAME@.py": b"plain\n",
                "docs/notes.txt.tmpl": b"@NAME@ and @@\n",
                "pkg/__init__.py": b"# nested\n",
                "bin/data.bin": b"\x00\xff\r\n\x01",
            },
        )

    def test_the_files_the_build_leaves_out_are_copied(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a", "README.md": "about\n", "docs/g.md": "g"},
            header='EXCLUDE = ["README.md", "docs"]',
        )

        export(root, self.dest)

        self.assertEqual(
            sorted(tree(self.dest)),
            ["README.md", "__init__.py", "a.txt", "docs/g.md"],
        )
        self.assertIn(
            'EXCLUDE = ["README.md", "docs"]',
            (self.dest / "__init__.py").read_text(),
        )

    def test_the_result_is_absolute_paths_sorted_by_their_text(self) -> None:
        root = write_bootstrap(
            self, {"b.txt": "b", "a/c.txt": "c", "a.txt": "a"}
        )

        result = export(root, self.dest)

        self.assertEqual(
            result,
            (
                self.dest / "__init__.py",
                self.dest / "a.txt",
                self.dest / "a" / "c.txt",
                self.dest / "b.txt",
            ),
        )
        self.assertTrue(all(p.is_file() for p in result))

    def test_a_relative_dest_is_resolved(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})
        cwd = make_tmp(self)
        chdir(self, cwd)

        result = export(root, Path("out"))

        self.assertEqual(
            result, ((cwd / "out" / "__init__.py"), cwd / "out" / "a.txt")
        )
        self.assertTrue(all(p.is_absolute() for p in result))

    def test_export_bootstrap_takes_a_loaded_bootstrap(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})

        result = export_bootstrap(load(root), self.dest)

        self.assertEqual(
            result, (self.dest / "__init__.py", self.dest / "a.txt")
        )
        self.assertEqual((self.dest / "a.txt").read_text(), "a")

    def test_the_package_exports_it(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})

        py_bootstrap.export(root, self.dest)

        self.assertTrue((self.dest / "a.txt").is_file())
        self.assertIn("export", py_bootstrap.__all__)
        self.assertIs(py_bootstrap.export, export)

    def test_the_copy_is_a_bootstrap_that_builds_as_the_original(self) -> None:
        root = write_bootstrap(
            self,
            {"@NAME@.py.tmpl": "class @NAME@: ...\n", "dot-x": "x\n"},
            "name = Param()",
        )
        out_a, out_b = make_tmp(self) / "a", make_tmp(self) / "b"

        export(root, self.dest)
        py_bootstrap.build(root, out_a, name="fish")
        py_bootstrap.build(self.dest, out_b, name="fish")

        self.assertEqual(tree(out_a), tree(out_b))
        self.assertEqual(sorted(tree(out_b)), [".x", "fish.py"])

    def test_a_symlink_to_a_file_is_copied_as_a_file(self) -> None:
        root = write_bootstrap(self, {"real.txt": "content\n"})
        os.symlink("real.txt", root / "alias.txt")

        export(root, self.dest)

        self.assertFalse((self.dest / "alias.txt").is_symlink())
        self.assertEqual((self.dest / "alias.txt").read_text(), "content\n")


class ExportModesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"
        before = os.umask(0o022)
        self.addCleanup(os.umask, before)

    def test_only_the_executable_bit_is_kept(self) -> None:
        root = write_bootstrap(
            self, {"run.sh": "#!/bin/sh\n", "a.txt": "a", "b.txt": "b"}
        )
        os.chmod(root / "run.sh", 0o700)
        os.chmod(root / "a.txt", 0o666)
        os.chmod(root / "b.txt", 0o600)

        export(root, self.dest)

        modes = {
            name: (self.dest / name).stat().st_mode & 0o777
            for name in ("run.sh", "a.txt", "b.txt")
        }
        self.assertEqual(
            modes, {"run.sh": 0o755, "a.txt": 0o644, "b.txt": 0o644}
        )


KEPT = {"__init__.py", "keep.txt", "a/keep.txt", "b/keep.txt", "docs/notes.txt"}


class ExportSkipsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_pycache_and_system_names_are_left_out_at_any_depth(self) -> None:
        root = write_bootstrap(
            self,
            {
                "keep.txt": "k",
                "__pycache__/x.pyc": "c",
                "pkg/__pycache__/y.pyc": "c",
                ".DS_Store": "s",
                "docs/.DS_Store": "s",
                "a/Thumbs.db": "s",
                "b/THUMBS.DB": "s",
                "docs/Desktop.INI": "s",
                "desktop.ini": "s",
                "._keep.txt": "s",
                "docs/._notes": "s",
                ".directory": "s",
                "__MACOSX/a.txt": "s",
                "docs/.AppleDouble/b": "s",
                ".Spotlight-V100/c": "s",
                "$RECYCLE.BIN/d": "s",
                "System Volume Information/e": "s",
                ".trash-1000/f": "s",
                ".Trash-1000/g": "s",
                "a/keep.txt": "k",
                "b/keep.txt": "k",
                "docs/notes.txt": "n",
            },
        )

        result = export(root, self.dest)

        self.assertEqual(
            {p.relative_to(self.dest).as_posix() for p in result},
            KEPT,
        )
        self.assertEqual(set(tree(self.dest)), KEPT)

    def test_names_of_the_tools_and_lookalikes_are_kept(self) -> None:
        names = [
            ".git/config",
            ".idea/misc.xml",
            ".gitignore",
            "dot-gitignore.tmpl",
            ".environment",
            "trash/a",
            ".trash/b",
            "a._b",
        ]
        root = write_bootstrap(self, {name: "x" for name in names})

        result = export(root, self.dest)

        self.assertEqual(
            {p.relative_to(self.dest).as_posix() for p in result},
            {"__init__.py", *names},
        )


class ExportDefaultDestTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.cwd = make_tmp(self)
        chdir(self, self.cwd)

    def test_the_default_is_a_directory_named_as_a_path_under_the_cwd(
        self,
    ) -> None:
        root = write_bootstrap(self, {"a.txt": "a"}, name="kit")

        result = export(root)

        self.assertEqual(
            result,
            (self.cwd / "kit" / "__init__.py", self.cwd / "kit" / "a.txt"),
        )
        self.assertEqual((self.cwd / "kit" / "a.txt").read_text(), "a")

    def test_the_default_of_an_id_is_the_part_after_the_last_slash(
        self,
    ) -> None:
        use_domains(self, [("good", "tstdom_good")])

        result = export("good/entity")

        self.assertEqual(
            {p.relative_to(self.cwd / "entity").as_posix() for p in result},
            {"__init__.py", "@PYTHON_NAME@.py.tmpl"},
        )
        self.assertFalse((self.cwd / "good").exists())

    def test_the_default_of_a_two_part_name_is_the_directory_name(
        self,
    ) -> None:
        """The id is `dom/op-policy`, the directory stays a package name."""
        make_domain_package(
            self,
            "tstdom_export_two",
            {
                "op_policy": (
                    "from py_bootstrap.params import Params\n\n"
                    'DESCRIPTION = "Policy"\n\n\n'
                    "class Params(Params):\n    pass\n"
                )
            },
        )
        patch_entry_points(self, [("dom", "tstdom_export_two")])

        result = export("dom/op-policy")

        self.assertEqual(
            {p.relative_to(self.cwd / "op_policy").as_posix() for p in result},
            {"__init__.py"},
        )
        self.assertFalse((self.cwd / "op-policy").exists())


class ExportConflictTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"
        self.root = write_bootstrap(
            self, {"a.txt": "new a", "b.txt": "new b", "c.txt": "new c"}
        )

    def test_existing_files_are_a_conflict_with_all_paths_and_no_write(
        self,
    ) -> None:
        write_files(self.dest, {"a.txt": "old a", "b.txt": "old b"})

        with self.assertRaises(errors.ConflictError) as caught:
            export(self.root, self.dest)

        self.assertEqual(
            sorted(caught.exception.paths),
            [self.dest / "a.txt", self.dest / "b.txt"],
        )
        self.assertEqual(
            tree(self.dest), {"a.txt": b"old a", "b.txt": b"old b"}
        )

    def test_force_overwrites_and_writes_the_rest(self) -> None:
        write_files(self.dest, {"a.txt": "old a", "extra.txt": "mine"})

        result = export(self.root, self.dest, force=True)

        self.assertEqual(len(result), 4)
        self.assertEqual((self.dest / "a.txt").read_text(), "new a")
        self.assertEqual((self.dest / "c.txt").read_text(), "new c")
        self.assertEqual((self.dest / "extra.txt").read_text(), "mine")

    def test_a_second_export_needs_force(self) -> None:
        export(self.root, self.dest)

        with self.assertRaises(errors.ConflictError):
            export(self.root, self.dest)

        self.assertEqual(len(export(self.root, self.dest, force=True)), 4)

    def test_a_dry_run_reports_no_conflict(self) -> None:
        write_files(self.dest, {"a.txt": "old a"})

        result = export(self.root, self.dest, dry_run=True)

        self.assertEqual(len(result), 4)
        self.assertEqual(tree(self.dest), {"a.txt": b"old a"})


class ExportDryRunTestCase(unittest.TestCase):
    def test_a_dry_run_writes_nothing_and_returns_the_real_paths(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a", "d/b.txt": "b"})
        dest = make_tmp(self) / "out"

        planned = export(root, dest, dry_run=True)

        self.assertFalse(dest.exists())
        self.assertEqual(export(root, dest), planned)


class ExportErrorsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_an_unknown_id_is_unknown(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        with self.assertRaises(errors.UnknownBootstrapError):
            export("good/nothing", self.dest)

        self.assertFalse(self.dest.exists())

    def test_a_broken_bootstrap_is_broken(self) -> None:
        root = make_tmp(self) / "broken"
        write_files(root, {"__init__.py": "raise RuntimeError('boom')\n"})

        with self.assertRaises(errors.BrokenBootstrapError):
            export(root, self.dest)

        self.assertFalse(self.dest.exists())

    def test_a_symlink_to_a_directory_is_an_error_and_nothing_is_written(
        self,
    ) -> None:
        root = write_bootstrap(self, {"docs/a.md": "a"})
        os.symlink("docs", root / "linked-docs")

        with self.assertRaises(errors.BootstrapError) as caught:
            export(root, self.dest)

        self.assertIn("linked-docs", str(caught.exception))
        self.assertNotIsInstance(caught.exception, errors.BrokenBootstrapError)
        self.assertFalse(self.dest.exists())

    def test_a_broken_symlink_is_an_error_and_nothing_is_written(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})
        os.symlink("missing", root / "dangling.txt")

        with self.assertRaises(errors.BootstrapError) as caught:
            export(root, self.dest)

        self.assertIn("dangling.txt", str(caught.exception))
        self.assertFalse(self.dest.exists())

    def test_a_file_where_the_dest_must_be_is_an_error(self) -> None:
        root = write_bootstrap(self, {"a.txt": "a"})
        write_files(self.dest.parent, {"out": "I am a file"})

        with self.assertRaises(errors.BootstrapError) as caught:
            export(root, self.dest)

        self.assertIn(str(self.dest), str(caught.exception))
        self.assertEqual(self.dest.read_text(), "I am a file")

    def test_a_file_where_a_subdirectory_must_be_is_an_error(self) -> None:
        root = write_bootstrap(self, {"docs/a.md": "a", "z.txt": "z"})
        write_files(self.dest, {"docs": "a file"})

        with self.assertRaises(errors.BootstrapError) as caught:
            export(root, self.dest)

        self.assertIn("docs", str(caught.exception))
        self.assertEqual(tree(self.dest), {"docs": b"a file"})


class ExportNotIntoItselfTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = write_bootstrap(self, {"a.txt": "a"}, name="kit")
        self.before = tree(self.root)

    def test_the_dest_that_is_the_bootstrap_is_an_error(self) -> None:
        for force in (False, True):
            with self.subTest(force=force):
                with self.assertRaises(errors.BootstrapError) as caught:
                    export(self.root, self.root, force=force)

                self.assertNotIsInstance(caught.exception, errors.ConflictError)
                self.assertEqual(tree(self.root), self.before)

    def test_a_dest_inside_the_bootstrap_is_an_error(self) -> None:
        with self.assertRaises(errors.BootstrapError):
            export(self.root, self.root / "copy")

        self.assertEqual(tree(self.root), self.before)
        self.assertFalse((self.root / "copy").exists())

    def test_a_dry_run_refuses_it_too(self) -> None:
        with self.assertRaises(errors.BootstrapError):
            export(self.root, self.root / "copy", dry_run=True)

    def test_the_default_dest_in_the_directory_of_the_bootstrap_is_refused(
        self,
    ) -> None:
        chdir(self, self.root)

        with self.assertRaises(errors.BootstrapError):
            export(self.root)

        self.assertEqual(tree(self.root), self.before)
        self.assertFalse((self.root / "kit").exists())

    def test_a_symlink_to_the_bootstrap_is_refused_as_the_bootstrap(
        self,
    ) -> None:
        link = make_tmp(self) / "link"
        os.symlink(self.root, link)

        for dest in (link, link / "sub"):
            with self.subTest(dest=dest):
                with self.assertRaises(errors.BootstrapError):
                    export(self.root, dest)

                self.assertEqual(tree(self.root), self.before)

    def test_a_bootstrap_reached_by_a_symlink_refuses_a_dest_inside_it(
        self,
    ) -> None:
        link = make_tmp(self) / "link"
        os.symlink(self.root, link)
        bootstrap = dataclasses.replace(load(self.root), root=link)

        with self.assertRaises(errors.BootstrapError):
            export_bootstrap(bootstrap, self.root / "copy")

        self.assertEqual(tree(self.root), self.before)
        self.assertFalse((self.root / "copy").exists())

    def test_the_parent_of_the_bootstrap_is_fine(self) -> None:
        result = export(self.root, self.root.parent)

        self.assertEqual(
            result,
            (self.root.parent / "__init__.py", self.root.parent / "a.txt"),
        )
