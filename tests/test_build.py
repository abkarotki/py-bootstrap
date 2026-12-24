import os
import unittest

import py_bootstrap
from py_bootstrap import errors
from py_bootstrap.build import build
from py_bootstrap.plan import OnConflict, Plan
from tests.helpers import (
    FIXTURES,
    forbid_entry_points,
    isolate_git,
    make_tmp,
    use_domains,
    write_bootstrap,
    write_files,
)

ENTITY = FIXTURES / "entity"


class BuildTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"

    def test_the_plan_carries_the_next_steps_rendered(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt.tmpl": "@WHO@"},
            "who = Param()",
            header='NEXT_STEPS = "Wire @WHO@."',
        )

        plan = build(root, self.dest, who="order")

        self.assertEqual(plan.next_steps, ("Wire order.",))

    def test_a_file_that_the_bootstrap_excludes_is_not_copied(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a", "README.md": "about the bootstrap\n"},
            header='EXCLUDE = ["README.md"]',
        )

        plan = build(root, self.dest)

        self.assertEqual([file.dest.name for file in plan.files], ["a.txt"])
        self.assertFalse((self.dest / "README.md").exists())

    def test_a_dry_run_carries_the_next_steps_too(self) -> None:
        root = write_bootstrap(
            self,
            {"a.txt": "a"},
            header='NEXT_STEPS = "Wire it."',
        )

        plan = build(root, self.dest, dry_run=True)

        self.assertEqual(plan.next_steps, ("Wire it.",))
        self.assertFalse(self.dest.exists())

    def test_a_bootstrap_by_path_is_written(self) -> None:
        build(ENTITY, self.dest, name="random-fish")

        self.assertEqual(
            (self.dest / "random_fish.py").read_text(),
            "class RandomFish: ...\n",
        )
        self.assertEqual((self.dest / ".gitignore").read_text(), ".venv\n")
        self.assertEqual(
            (self.dest / "README.md").read_text(),
            "Keeps @NOT_A_PLACEHOLDER@ as it is.\n",
        )
        self.assertEqual(
            (self.dest / "docs" / "notes.txt").read_text(), "random-fish\n"
        )
        self.assertFalse((self.dest / "__init__.py").exists())

    def test_a_reference_may_be_a_string_that_looks_like_a_path(self) -> None:
        build(str(ENTITY), self.dest, name="order")

        self.assertTrue((self.dest / "order.py").exists())

    def test_the_plan_that_was_applied_is_returned(self) -> None:
        plan = build(ENTITY, self.dest, name="order")

        self.assertIsInstance(plan, Plan)
        self.assertEqual(
            sorted(
                f.dest.relative_to(plan.dest).as_posix() for f in plan.files
            ),
            [".gitignore", "README.md", "docs/notes.txt", "order.py"],
        )
        for file in plan.files:
            self.assertEqual(file.dest.read_bytes(), file.content)

    def test_it_is_public_in_the_package(self) -> None:
        self.assertIs(py_bootstrap.build, build)
        self.assertIs(py_bootstrap.OnConflict, OnConflict)

    def test_a_dry_run_returns_the_plan_and_writes_nothing(self) -> None:
        plan = build(ENTITY, self.dest, dry_run=True, name="order")

        self.assertEqual(len(plan.files), 4)
        self.assertFalse(self.dest.exists())

    def test_a_missing_param_leaves_the_destination_untouched(self) -> None:
        with self.assertRaises(errors.MissingParamsError) as caught:
            build(ENTITY, self.dest)

        self.assertEqual(caught.exception.names, ["name"])
        self.assertFalse(self.dest.exists())

    def test_an_invalid_value_leaves_the_destination_untouched(self) -> None:
        with self.assertRaises(errors.InvalidParamError):
            build(ENTITY, self.dest, name="../../etc")

        self.assertFalse(self.dest.exists())

    def test_an_unknown_param_is_refused(self) -> None:
        with self.assertRaises(errors.UnknownParamError) as caught:
            build(ENTITY, self.dest, name="order", colour="red")

        self.assertEqual(caught.exception.names, ["colour"])
        self.assertFalse(self.dest.exists())

    def test_a_template_with_a_typo_writes_nothing(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError):
            build(FIXTURES / "typo", self.dest, name="order")

        self.assertFalse(self.dest.exists())

    def test_a_bootstrap_that_is_not_there_is_unknown(self) -> None:
        with self.assertRaises(errors.UnknownBootstrapError):
            build(FIXTURES / "nowhere", self.dest, name="order")

    def test_a_broken_bootstrap_is_broken(self) -> None:
        with self.assertRaises(errors.BrokenBootstrapError):
            build(FIXTURES / "broken_raises", self.dest)

        self.assertFalse(self.dest.exists())

    def test_an_optional_param_may_be_given(self) -> None:
        build(
            FIXTURES / "command", self.dest, name="order", description="Does it"
        )

        self.assertEqual(
            (self.dest / "order.txt").read_text(), "Order: Does it\n"
        )

    def test_an_optional_param_has_its_default(self) -> None:
        build(FIXTURES / "command", self.dest, name="order")

        self.assertEqual((self.dest / "order.txt").read_text(), "Order: \n")


class WrittenModesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"
        before = os.umask(0o022)
        self.addCleanup(os.umask, before)

    def mode(self, name: str) -> int:
        return (self.dest / name).stat().st_mode & 0o777

    def test_a_world_writable_source_is_not_written_world_writable(
        self,
    ) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a", "b.txt.tmpl": "b"})
        os.chmod(bootstrap / "a.txt", 0o666)
        os.chmod(bootstrap / "b.txt.tmpl", 0o666)

        plan = build(bootstrap, self.dest)

        self.assertEqual({f.mode for f in plan.files}, {0o644})
        self.assertEqual(self.mode("a.txt"), 0o644)
        self.assertEqual(self.mode("b.txt"), 0o644)

    def test_the_executable_bit_is_written_and_the_others_are_not(self) -> None:
        bootstrap = write_bootstrap(
            self,
            {"run.sh": "x", "tool.sh.tmpl": "x", "plain.txt": "x"},
        )
        os.chmod(bootstrap / "run.sh", 0o700)
        os.chmod(bootstrap / "tool.sh.tmpl", 0o755)
        os.chmod(bootstrap / "plain.txt", 0o600)

        build(bootstrap, self.dest)

        self.assertEqual(self.mode("run.sh"), 0o755)
        self.assertEqual(self.mode("tool.sh"), 0o755)
        self.assertEqual(self.mode("plain.txt"), 0o644)

    def test_a_read_only_source_does_not_block_a_later_force(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "new"})
        os.chmod(bootstrap / "a.txt", 0o444)
        build(bootstrap, self.dest)
        self.assertEqual(self.mode("a.txt"), 0o644)

        build(bootstrap, self.dest, on_conflict=OnConflict.OVERWRITE)

        self.assertEqual((self.dest / "a.txt").read_text(), "new")


class SymlinkTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"

    def test_a_symlink_to_a_file_is_written_as_that_file(self) -> None:
        bootstrap = write_bootstrap(self, {"real.txt": "content\n"})
        os.symlink("real.txt", bootstrap / "alias.txt")

        build(bootstrap, self.dest)

        self.assertFalse((self.dest / "alias.txt").is_symlink())
        self.assertEqual((self.dest / "alias.txt").read_text(), "content\n")

    def test_a_symlink_to_a_directory_is_an_error_and_writes_nothing(
        self,
    ) -> None:
        bootstrap = write_bootstrap(self, {"docs/a.md": "a"})
        os.symlink("docs", bootstrap / "linked-docs")

        with self.assertRaises(errors.BootstrapError) as caught:
            build(bootstrap, self.dest)

        self.assertIn("linked-docs", str(caught.exception))
        self.assertFalse(self.dest.exists())

    def test_a_broken_symlink_is_an_error_and_writes_nothing(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        os.symlink("missing", bootstrap / "dangling.txt")

        with self.assertRaises(errors.BootstrapError) as caught:
            build(bootstrap, self.dest)

        self.assertIn("dangling.txt", str(caught.exception))
        self.assertFalse(self.dest.exists())


class ConflictTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = write_files(make_tmp(self) / "out", {"order.py": "old\n"})

    def test_an_existing_file_is_an_error_and_nothing_is_written(self) -> None:
        with self.assertRaises(errors.ConflictError) as caught:
            build(ENTITY, self.dest, name="order")

        self.assertEqual(caught.exception.paths, [self.dest / "order.py"])
        self.assertEqual((self.dest / "order.py").read_text(), "old\n")
        self.assertFalse((self.dest / "README.md").exists())

    def test_a_dry_run_onto_an_existing_file_reports_no_conflict(self) -> None:
        plan = build(ENTITY, self.dest, dry_run=True, name="order")

        self.assertIn(self.dest / "order.py", [f.dest for f in plan.files])
        self.assertEqual((self.dest / "order.py").read_text(), "old\n")
        self.assertFalse((self.dest / "README.md").exists())

    def test_skip_keeps_the_existing_file(self) -> None:
        build(ENTITY, self.dest, on_conflict=OnConflict.SKIP, name="order")

        self.assertEqual((self.dest / "order.py").read_text(), "old\n")
        self.assertTrue((self.dest / "README.md").exists())

    def test_overwrite_replaces_the_existing_file(self) -> None:
        build(ENTITY, self.dest, on_conflict=OnConflict.OVERWRITE, name="order")

        self.assertEqual(
            (self.dest / "order.py").read_text(), "class Order: ...\n"
        )


class BuildByIdTestCase(unittest.TestCase):
    def test_a_bootstrap_of_a_domain(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        dest = make_tmp(self) / "out"

        build("good/entity", dest, name="order")

        self.assertEqual((dest / "order.py").read_text(), "class Order: ...\n")

    def test_a_broken_sibling_does_not_matter(self) -> None:
        use_domains(self, [("good", "tstdom_good")])
        dest = make_tmp(self) / "out"

        with self.assertRaises(errors.BrokenBootstrapError):
            build("good/broken", dest)
        build("good/entity", dest, name="order")

        self.assertTrue((dest / "order.py").exists())

    def test_an_unknown_id_is_unknown(self) -> None:
        use_domains(self, [("good", "tstdom_good")])

        with self.assertRaises(errors.UnknownBootstrapError):
            build("good/nothing", make_tmp(self) / "out", name="order")


class BuildFromGitConfigTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"

    def test_the_author_comes_from_git_config_and_the_name_is_not_asked(
        self,
    ) -> None:
        isolate_git(
            self, "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"
        )

        build(FIXTURES / "author", self.dest)

        self.assertEqual(
            (self.dest / "AUTHORS").read_text(), "Ann Lee <ann@example.com>\n"
        )

    def test_a_given_author_wins_over_git_config(self) -> None:
        isolate_git(
            self, "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"
        )

        build(FIXTURES / "author", self.dest, author="Bob")

        self.assertEqual(
            (self.dest / "AUTHORS").read_text(), "Bob <ann@example.com>\n"
        )

    def test_with_no_git_config_the_author_is_required(self) -> None:
        isolate_git(self, None)

        with self.assertRaises(errors.MissingParamsError) as caught:
            build(FIXTURES / "author", self.dest)

        self.assertEqual(
            sorted(caught.exception.names), ["author", "author_email"]
        )
        self.assertFalse(self.dest.exists())

    def test_a_param_that_no_template_uses_is_not_an_option(self) -> None:
        isolate_git(self, "[user]\n\tname = Ann\n\temail = a@example.com\n")

        with self.assertRaises(errors.UnknownParamError) as caught:
            build(FIXTURES / "author", self.dest, name="order")

        self.assertEqual(caught.exception.names, ["name"])


class DestTypeTestCase(unittest.TestCase):
    def test_the_destination_is_created_with_its_parents(self) -> None:
        forbid_entry_points(self)
        dest = make_tmp(self) / "a" / "b" / "c"

        build(ENTITY, dest, name="order")

        self.assertTrue((dest / "order.py").exists())


class FailureWhileWritingTestCase(unittest.TestCase):
    def setUp(self) -> None:
        forbid_entry_points(self)
        self.dest = make_tmp(self) / "out"

    def test_a_directory_that_is_a_file_leaves_the_rest_unwritten(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a", "pkg/z.txt": "z"})
        write_files(self.dest, {"pkg": "i am a file"})

        with self.assertRaises(errors.BootstrapError):
            build(bootstrap, self.dest)

        self.assertFalse((self.dest / "a.txt").exists())

    def test_a_directory_where_a_file_goes_is_an_error_with_force(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "new", "z.txt": "new"})
        write_files(self.dest, {"a.txt": "old"})
        (self.dest / "z.txt").mkdir()

        with self.assertRaises(errors.BootstrapError) as caught:
            build(bootstrap, self.dest, on_conflict=OnConflict.OVERWRITE)

        self.assertIn("z.txt", str(caught.exception))
        self.assertEqual((self.dest / "a.txt").read_text(), "old")

    def test_a_destination_that_is_a_file_is_an_error(self) -> None:
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        write_files(self.dest.parent, {"out": "i am a file"})

        with self.assertRaises(errors.BootstrapError):
            build(bootstrap, self.dest)

        self.assertEqual(self.dest.read_text(), "i am a file")

    def test_a_read_only_destination_is_an_error_with_its_path(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root writes into a read-only directory")
        bootstrap = write_bootstrap(self, {"a.txt": "a"})
        self.dest.mkdir()
        self.dest.chmod(0o500)
        self.addCleanup(self.dest.chmod, 0o700)

        with self.assertRaises(errors.BootstrapError) as caught:
            build(bootstrap, self.dest)

        self.assertIn(str(self.dest), str(caught.exception))


class StrictComputedTestCase(unittest.TestCase):
    def test_a_computed_that_raises_is_a_bootstrap_error(self) -> None:
        forbid_entry_points(self)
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

        with self.assertRaises(errors.BootstrapError) as caught:
            build(bootstrap, dest)

        self.assertIn("python_version_minor", str(caught.exception))
        self.assertFalse(dest.exists())


class NulInPathTestCase(unittest.TestCase):
    def test_a_nul_byte_in_a_rendered_path_is_a_destination_error(self) -> None:
        forbid_entry_points(self)
        dest = make_tmp(self) / "out"
        bootstrap = write_bootstrap(
            self, {"@WHERE@/a.txt": "a"}, "where = Param()"
        )

        with self.assertRaises(errors.DestinationError):
            build(bootstrap, dest, where="a\0b")

        self.assertFalse(dest.exists())


class PublicApiTestCase(unittest.TestCase):
    def test_list_bootstraps_and_listed_are_exported(self) -> None:
        from py_bootstrap.discovery import Listed, list_bootstraps

        self.assertIs(py_bootstrap.list_bootstraps, list_bootstraps)
        self.assertIs(py_bootstrap.Listed, Listed)

    def test_they_are_in_all(self) -> None:
        self.assertIn("list_bootstraps", py_bootstrap.__all__)
        self.assertIn("Listed", py_bootstrap.__all__)


class BuildSystemFilesTestCase(unittest.TestCase):
    def test_a_system_file_of_a_bootstrap_is_never_built(self) -> None:
        root = write_bootstrap(
            self,
            {
                "a.txt": "a",
                "Thumbs.db": "s",
                "docs/.DS_Store": "s",
                "docs/b.txt": "b",
                "__MACOSX/c.txt": "s",
                "._a.txt": "s",
            },
        )
        dest = make_tmp(self) / "out"

        build(root, dest)

        self.assertEqual(
            sorted(
                p.relative_to(dest).as_posix()
                for p in dest.rglob("*")
                if p.is_file()
            ),
            ["a.txt", "docs/b.txt"],
        )
        self.assertEqual(
            py_bootstrap.describe(root)["files"], ["a.txt", "docs/b.txt"]
        )
