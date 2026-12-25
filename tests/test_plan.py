import dataclasses
import logging
import os
import unittest
from pathlib import Path

from py_bootstrap import errors
from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.discovery import load
from py_bootstrap.params import (
    NameParams,
    Param,
    Params,
    computed,
)
from py_bootstrap.plan import (
    Described,
    Diagnosis,
    OnConflict,
    Plan,
    PlannedFile,
    apply_plan,
    describe,
    diagnose,
    find_conflicts,
    make_plan,
)
from tests.helpers import (
    FIXTURES,
    TstAuthor,
    TstDescription,
    TstPython,
    chdir,
    isolate_git,
    make_tmp,
    purge_path_modules,
    write_files,
)


def make_bootstrap(
    test: unittest.TestCase,
    files: dict[str, str | bytes],
    params: type[Params] = NameParams,
) -> Bootstrap:
    """A bootstrap of `files` (and an empty descriptor) in a temporary dir."""
    root = write_files(
        make_tmp(test) / "bootstrap", {"__init__.py": "", **files}
    )
    return Bootstrap(
        id="tst/bootstrap", root=root, description="A test", params=params
    )


def names(params: tuple[Param, ...]) -> list[str]:
    return [param.name for param in params]


def contents(plan: Plan) -> dict[str, bytes]:
    return {
        file.dest.relative_to(plan.dest).as_posix(): file.content
        for file in plan.files
    }


class CyclicParams(Params):
    """Two defaults that read each other."""

    a = Param(lambda params: params.b)
    b = Param(lambda params: params.a)


class DescribeTestCase(unittest.TestCase):
    def test_an_entity_asks_for_the_name_alone(self) -> None:
        bootstrap = make_bootstrap(
            self, {"@PYTHON_NAME@.py.tmpl": "class @CLASS_NAME@: ...\n"}
        )

        described = describe(bootstrap)

        self.assertIsInstance(described, Described)
        self.assertEqual(names(described.required), ["name"])
        self.assertEqual(described.optional, ())

    def test_a_param_that_cannot_be_derived_has_its_reason(self) -> None:
        isolate_git(self, None)

        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@AUTHOR@ @NAME@"}, params=P
        )

        described = describe(bootstrap)

        self.assertEqual(
            described.reasons, {"author": "git config user.name is not set"}
        )

    def test_a_param_with_no_default_has_no_reason(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"})

        self.assertEqual(describe(bootstrap).reasons, {})

    def test_the_params_are_the_params_of_the_class(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"})

        described = describe(bootstrap)

        self.assertIs(described.required[0], NameParams.name)

    def test_nothing_is_asked_when_nothing_is_used(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})

        described = describe(bootstrap)

        self.assertEqual((described.required, described.optional), ((), ()))

    def test_a_param_with_a_default_is_optional(self) -> None:
        class P(NameParams, TstPython): ...

        bootstrap = make_bootstrap(
            self, {"Makefile.tmpl": "PYTHONS = @PYTHON@\n"}, params=P
        )

        described = describe(bootstrap)

        self.assertEqual(described.required, ())
        self.assertEqual(names(described.optional), ["python"])

    def test_a_computed_brings_the_params_it_reads(self) -> None:
        class P(NameParams, TstPython): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@PYTHON_VERSION_MINOR@"}, params=P
        )

        described = describe(bootstrap)

        self.assertEqual(described.required, ())
        self.assertEqual(names(described.optional), ["python"])

    def test_a_computed_that_reads_two_params_brings_both(self) -> None:
        class P(NameParams):
            extra = Param("x")

            @computed
            def both(self) -> str:
                return self.name + self.extra

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@BOTH@"}, params=P)

        described = describe(bootstrap)

        self.assertEqual(names(described.required), ["name"])
        self.assertEqual(names(described.optional), ["extra"])

    def test_a_computed_that_makes_the_name_required(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@CLASS_NAME@"})

        described = describe(bootstrap)

        self.assertEqual(names(described.required), ["name"])

    def test_a_declared_param_that_nothing_uses_is_not_an_option(self) -> None:
        class P(NameParams, TstDescription, TstAuthor): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        described = describe(bootstrap)

        self.assertEqual(names(described.required), ["name"])
        self.assertEqual(described.optional, ())

    def test_a_computed_that_nothing_uses_is_not_run(self) -> None:
        class P(NameParams):
            @computed
            def never(self) -> str:
                raise RuntimeError("not asked")

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(names(describe(bootstrap).required), ["name"])

    def test_a_param_without_a_default_is_required(self) -> None:
        class P(Params):
            owner = Param(cli_help="who")

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@OWNER@"}, params=P)

        self.assertEqual(names(describe(bootstrap).required), ["owner"])

    def test_a_placeholder_in_a_path_counts(self) -> None:
        bootstrap = make_bootstrap(self, {"@NAME@.txt": "a"})

        self.assertEqual(names(describe(bootstrap).required), ["name"])

    def test_a_file_that_is_not_a_template_is_not_scanned(self) -> None:
        bootstrap = make_bootstrap(self, {"README.md": "@WHATEVER@ stays"})

        described = describe(bootstrap)

        self.assertEqual((described.required, described.optional), ((), ()))

    def test_an_escaped_at_is_not_a_placeholder(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@@X@@"})

        self.assertEqual(describe(bootstrap).required, ())

    def test_a_typo_in_a_template_is_an_error_not_an_option(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@CLASS_NAEM@"})

        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            describe(bootstrap)

        self.assertIn("@CLASS_NAEM@", caught.exception.args[0])

    def test_an_unknown_placeholder_in_a_path_is_an_error(self) -> None:
        bootstrap = make_bootstrap(self, {"@NOPE@.txt": "a"})

        with self.assertRaises(errors.UnknownPlaceholderError):
            describe(bootstrap)

    def test_a_default_from_git_config_is_optional_when_it_is_set(self) -> None:
        isolate_git(self, "[user]\n\tname = Ann\n\temail = a@example.com\n")

        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@AUTHOR@"}, params=P)

        described = describe(bootstrap)

        self.assertEqual(described.required, ())
        self.assertEqual(names(described.optional), ["author"])

    def test_a_default_from_git_config_is_required_when_it_is_not(self) -> None:
        isolate_git(self, None)

        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@AUTHOR@ @AUTHOR_EMAIL@"}, params=P
        )

        described = describe(bootstrap)

        self.assertEqual(
            sorted(names(described.required)), ["author", "author_email"]
        )
        self.assertEqual(described.optional, ())

    def test_a_cycle_of_defaults_is_a_plain_bootstrap_error(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@A@"}, params=CyclicParams
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            describe(bootstrap)

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_the_files_are_sorted_and_their_names_resolved(self) -> None:
        bootstrap = make_bootstrap(
            self,
            {
                "README.md": "r",
                "Makefile.tmpl": "m",
                "dot-gitignore": "g",
                "@PYTHON_NAME@/__init__.py.tmpl": "i",
                "dot-github/workflows/ci.yml.tmpl": "c",
            },
        )

        self.assertEqual(
            describe(bootstrap).files,
            (
                ".github/workflows/ci.yml",
                ".gitignore",
                "@PYTHON_NAME@/__init__.py",
                "Makefile",
                "README.md",
            ),
        )

    def test_the_descriptor_is_not_among_the_files(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})

        self.assertEqual(describe(bootstrap).files, ("a.txt",))


def with_steps(
    bootstrap: Bootstrap, text: str, *includes: Bootstrap
) -> Bootstrap:
    return dataclasses.replace(
        bootstrap, next_steps=text, includes=tuple(includes)
    )


class ExcludeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def bootstrap(self) -> Bootstrap:
        return dataclasses.replace(
            make_bootstrap(
                self,
                {
                    "a.txt.tmpl": "@NAME@",
                    "README.md.tmpl": "@UNDECLARED@ and @OTHER@",
                    "docs/@TITLE@.md": "x",
                },
            ),
            exclude=("README.md.tmpl", "docs"),
        )

    def test_an_excluded_file_is_not_planned(self) -> None:
        plan = make_plan(self.bootstrap(), self.dest, {"name": "n"})

        self.assertEqual([file.dest.name for file in plan.files], ["a.txt"])

    def test_an_excluded_file_is_not_described(self) -> None:
        described = describe(self.bootstrap())

        self.assertEqual(described.files, ("a.txt",))
        self.assertEqual(names(described.required), ["name"])
        self.assertEqual(described.optional, ())

    def test_a_placeholder_of_an_excluded_file_is_no_mistake(self) -> None:
        diagnosis = diagnose(self.bootstrap())

        self.assertEqual(diagnosis.unknown, ())

    def test_a_build_writes_nothing_of_it(self) -> None:
        bootstrap = self.bootstrap()

        apply_plan(make_plan(bootstrap, self.dest, {"name": "n"}))

        self.assertEqual(
            sorted(path.name for path in self.dest.rglob("*")), ["a.txt"]
        )


class NextStepsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_the_text_is_rendered_with_the_params_and_stripped(self) -> None:
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}),
            "\nWire @NAME@ into the unit.\n",
        )

        plan = make_plan(bootstrap, self.dest, {"name": "order"})

        self.assertEqual(plan.next_steps, ("Wire order into the unit.",))

    def test_a_double_at_is_a_literal_at(self) -> None:
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}), "Mail me@@example.com"
        )

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.next_steps, ("Mail me@example.com",))

    def test_a_bootstrap_with_none_has_no_steps(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})

        self.assertEqual(make_plan(bootstrap, self.dest, {}).next_steps, ())

    def test_the_includer_comes_first_and_the_includes_see_all_params(
        self,
    ) -> None:
        included = dataclasses.replace(
            make_bootstrap(self, {"i.txt": "i"}),
            id="tst/inc",
            next_steps="Included for @NAME@.",
        )
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}), "Own for @NAME@.", included
        )

        plan = make_plan(bootstrap, self.dest, {"name": "order"})

        self.assertEqual(
            plan.next_steps, ("Own for order.", "Included for order.")
        )

    def test_an_undeclared_placeholder_fails_before_a_write(self) -> None:
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}), "Wire @NOBODY@."
        )

        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertEqual(caught.exception.name, "NOBODY")
        self.assertIn("NEXT_STEPS of tst/bootstrap", str(caught.exception))
        self.assertFalse(self.dest.exists())

    def test_a_param_that_only_the_text_uses_is_asked(self) -> None:
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}), "Wire @NAME@."
        )

        described = describe(bootstrap)

        self.assertEqual(names(described.required), ["name"])
        with self.assertRaises(errors.MissingParamsError):
            make_plan(bootstrap, self.dest, {})

    def test_describe_gives_the_texts_as_written_in_order(self) -> None:
        included = dataclasses.replace(
            make_bootstrap(self, {"i.txt": "i"}),
            id="tst/inc",
            next_steps=" Second @NAME@. ",
        )
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt": "a"}), "First @NAME@.", included
        )

        described = describe(bootstrap)

        self.assertEqual(
            described.next_steps, ("First @NAME@.", "Second @NAME@.")
        )

    def test_describe_has_none_for_a_bootstrap_with_none(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})

        self.assertEqual(describe(bootstrap).next_steps, ())

    def test_a_param_only_the_text_uses_is_not_unused(self) -> None:
        class Own(NameParams):
            title_line = Param("x")

        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=Own),
            "Say @TITLE_LINE@.",
        )

        diagnosis = diagnose(bootstrap)

        self.assertEqual((diagnosis.unknown, diagnosis.unused_own), ((), ()))

    def test_diagnose_reports_a_typo_of_the_text(self) -> None:
        bootstrap = with_steps(
            make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}), "Wire @TYPO@."
        )

        self.assertEqual(diagnose(bootstrap).unknown, ("typo",))


class DiagnoseTestCase(unittest.TestCase):
    def own(self) -> type[Params]:
        class Own(NameParams): ...

        return Own

    def test_a_consistent_bootstrap_has_an_empty_diagnosis(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@"}, params=self.own()
        )

        diagnosis = diagnose(bootstrap)

        self.assertIsInstance(diagnosis, Diagnosis)
        self.assertEqual((diagnosis.unknown, diagnosis.unused_own), ((), ()))

    def test_a_placeholder_that_is_not_declared_is_unknown(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@ @REPO@"}, params=self.own()
        )

        diagnosis = diagnose(bootstrap)

        self.assertEqual(diagnosis.unknown, ("repo",))

    def test_a_placeholder_in_a_path_that_is_not_declared_is_unknown(
        self,
    ) -> None:
        bootstrap = make_bootstrap(
            self, {"@REPO@.txt": "a", "b.txt.tmpl": "@NAME@"}, params=self.own()
        )

        self.assertEqual(diagnose(bootstrap).unknown, ("repo",))

    def test_a_param_of_its_own_that_nothing_uses_is_unused(self) -> None:
        class P(NameParams):
            repo = Param("")

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ("repo",))

    def test_a_computed_of_its_own_that_nothing_uses_is_unused(self) -> None:
        class P(NameParams):
            @computed
            def shout(self) -> str:
                return self.name.upper()

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ("shout",))

    def test_an_inherited_param_that_nothing_uses_is_fine(self) -> None:
        class P(NameParams, TstAuthor, TstDescription): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        diagnosis = diagnose(bootstrap)

        self.assertEqual((diagnosis.unknown, diagnosis.unused_own), ((), ()))

    def test_a_param_used_through_a_computed_is_used(self) -> None:
        class P(Params):
            base = Param("x")

            @computed
            def derived(self) -> str:
                return self.base * 2

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@DERIVED@"}, params=P)

        diagnosis = diagnose(bootstrap)

        self.assertEqual((diagnosis.unknown, diagnosis.unused_own), ((), ()))

    def test_a_param_used_in_a_path_only_is_used(self) -> None:
        class P(Params):
            where = Param("x")

        bootstrap = make_bootstrap(self, {"@WHERE@/a.txt": "a"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ())

    def test_a_descriptor_that_points_at_a_mixin_owns_its_attributes(
        self,
    ) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@"}, params=NameParams
        )

        self.assertEqual(
            set(diagnose(bootstrap).unused_own),
            {"python_name", "hyphen_name", "upper_name", "class_name", "title"},
        )

    def test_diagnose_reports_a_typo_where_describe_fails(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@CLASS_NAEM@"}, params=self.own()
        )

        self.assertEqual(diagnose(bootstrap).unknown, ("class_naem",))


class MakePlanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_the_files_are_rendered(self) -> None:
        bootstrap = make_bootstrap(
            self,
            {
                "dot-gitignore": ".venv\n",
                "@PYTHON_NAME@/__init__.py.tmpl": "NAME = '@UPPER_NAME@'\n",
                "dot-github/workflows/ci.yml.tmpl": "${{ matrix.python }}\n",
                "Makefile.tmpl": "x:\n\t@echo $@ @@ done\n",
                "docs/readme.md": "@NAME@ stays\n",
            },
        )

        plan = make_plan(bootstrap, self.dest, {"name": "random-fish"})

        self.assertEqual(
            contents(plan),
            {
                ".gitignore": b".venv\n",
                "random_fish/__init__.py": b"NAME = 'RANDOM_FISH'\n",
                ".github/workflows/ci.yml": b"${{ matrix.python }}\n",
                "Makefile": b"x:\n\t@echo $@ @ done\n",
                "docs/readme.md": b"@NAME@ stays\n",
            },
        )

    def test_the_plan_is_of_absolute_paths_under_dest(self) -> None:
        bootstrap = make_bootstrap(self, {"a/b.txt": "b"})

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.dest, self.dest)
        self.assertEqual(len(plan.files), 1)
        self.assertIsInstance(plan.files[0], PlannedFile)
        self.assertEqual(plan.files[0].dest, self.dest / "a" / "b.txt")
        self.assertTrue(plan.files[0].dest.is_absolute())

    def test_a_relative_dest_is_resolved_in_the_plan(self) -> None:
        cwd = make_tmp(self)
        chdir(self, cwd)
        bootstrap = make_bootstrap(self, {"a/b.txt": "b"})

        plan = make_plan(bootstrap, Path("out"), {})

        self.assertEqual(plan.dest, (cwd / "out").resolve())
        self.assertTrue(plan.dest.is_absolute())
        self.assertEqual(plan.files[0].dest, plan.dest / "a" / "b.txt")
        self.assertFalse((cwd / "out").exists())

    def test_the_descriptor_is_not_in_the_plan(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(set(contents(plan)), {"a.txt"})

    def test_nothing_is_written(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt": "a", "d/b.txt.tmpl": "@NAME@"}
        )

        make_plan(bootstrap, self.dest, {"name": "x-y"})

        self.assertFalse(self.dest.exists())

    def test_a_file_that_is_not_a_template_is_copied_as_bytes(self) -> None:
        data = b"\x00\xff@NAME@\r\n\x80"
        bootstrap = make_bootstrap(self, {"data.bin": data})

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(contents(plan), {"data.bin": data})

    def test_the_line_ends_of_a_template_are_kept(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "a\r\n@NAME@\r\nb\n"})

        plan = make_plan(bootstrap, self.dest, {"name": "x"})

        self.assertEqual(contents(plan), {"a.txt": b"a\r\nx\r\nb\n"})

    def test_a_template_is_utf8(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "caf\u00e9 @NAME@\n"})

        plan = make_plan(bootstrap, self.dest, {"name": "x"})

        self.assertEqual(
            contents(plan), {"a.txt": "caf\u00e9 x\n".encode("utf-8")}
        )

    def test_a_template_that_is_not_utf8_names_its_path(self) -> None:
        bootstrap = make_bootstrap(
            self, {"sub/bad.txt.tmpl": b"\xff\xfe @NAME@"}
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {"name": "x"})

        self.assertIn("bad.txt.tmpl", caught.exception.args[0])
        self.assertFalse(self.dest.exists())

    def test_the_executable_bit_of_the_source_is_kept(self) -> None:
        bootstrap = make_bootstrap(
            self,
            {
                "run.sh": "#!/bin/sh\n",
                "tool.sh.tmpl": "#!/bin/sh\n",
                "a.txt": "a",
            },
        )
        os.chmod(bootstrap.root / "run.sh", 0o755)
        os.chmod(bootstrap.root / "tool.sh.tmpl", 0o755)
        os.chmod(bootstrap.root / "a.txt", 0o644)

        plan = make_plan(bootstrap, self.dest, {})

        modes = {file.dest.name: file.mode & 0o777 for file in plan.files}
        self.assertEqual(
            modes, {"run.sh": 0o755, "tool.sh": 0o755, "a.txt": 0o644}
        )

    def planned_modes(self, files: dict[str, int]) -> dict[str, int]:
        bootstrap = make_bootstrap(
            self, {name: "#!/bin/sh\n" for name in files}
        )
        for name, mode in files.items():
            os.chmod(bootstrap.root / name, mode)

        plan = make_plan(bootstrap, self.dest, {})

        return {file.dest.name: file.mode for file in plan.files}

    def test_of_the_permission_bits_only_the_executable_one_is_kept(
        self,
    ) -> None:
        modes = self.planned_modes(
            {
                "rw.txt": 0o666,
                "ro.txt": 0o444,
                "private.txt": 0o600,
                "exec700.sh": 0o700,
                "exec755.sh": 0o755,
                "exec775.sh": 0o775,
                "group-exec.sh": 0o650,
                "other-exec.sh": 0o601,
            }
        )

        self.assertEqual(
            modes,
            {
                "rw.txt": 0o644,
                "ro.txt": 0o644,
                "private.txt": 0o644,
                "exec700.sh": 0o755,
                "exec755.sh": 0o755,
                "exec775.sh": 0o755,
                "group-exec.sh": 0o755,
                "other-exec.sh": 0o755,
            },
        )

    def test_the_same_rule_holds_for_a_template(self) -> None:
        modes = self.planned_modes(
            {
                "rw.txt.tmpl": 0o666,
                "ro.txt.tmpl": 0o444,
                "run.sh.tmpl": 0o700,
                "tool.sh.tmpl": 0o755,
            }
        )

        self.assertEqual(
            modes,
            {
                "rw.txt": 0o644,
                "ro.txt": 0o644,
                "run.sh": 0o755,
                "tool.sh": 0o755,
            },
        )

    def test_a_default_is_used_when_the_param_is_not_given(self) -> None:
        class P(NameParams, TstDescription): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@: [@DESCRIPTION@]"}, params=P
        )

        plan = make_plan(bootstrap, self.dest, {"name": "x"})

        self.assertEqual(contents(plan), {"a.txt": b"x: []"})

    def test_a_given_value_wins_over_the_default(self) -> None:
        class P(NameParams, TstDescription): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@: [@DESCRIPTION@]"}, params=P
        )

        plan = make_plan(
            bootstrap, self.dest, {"name": "x", "description": "A tool"}
        )

        self.assertEqual(contents(plan), {"a.txt": b"x: [A tool]"})

    # -- the errors, one by one, writing nothing ---------------------------

    def test_a_missing_param_lists_them_all(self) -> None:
        class P(Params):
            first = Param()
            second = Param()
            third = Param("kept")

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@FIRST@ @SECOND@ @THIRD@"}, params=P
        )

        with self.assertRaises(errors.MissingParamsError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertEqual(sorted(caught.exception.names), ["first", "second"])
        self.assertFalse(self.dest.exists())

    def test_a_missing_param_with_one_given(self) -> None:
        class P(Params):
            first = Param()
            second = Param()

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@FIRST@ @SECOND@"}, params=P
        )

        with self.assertRaises(errors.MissingParamsError) as caught:
            make_plan(bootstrap, self.dest, {"first": "1"})

        self.assertEqual(caught.exception.names, ["second"])

    def test_a_default_that_cannot_be_derived_is_a_missing_param(self) -> None:
        isolate_git(self, None)

        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@AUTHOR@ @NAME@"}, params=P
        )

        with self.assertRaises(errors.MissingParamsError) as caught:
            make_plan(bootstrap, self.dest, {"name": "x"})

        self.assertEqual(caught.exception.names, ["author"])
        self.assertEqual(
            str(caught.exception.args[0]),
            "required and not given: author (git config user.name is not set)",
        )

    def test_a_required_param_with_no_reason_is_a_bare_name(self) -> None:
        class P(Params):
            first = Param()
            second = Param()

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@FIRST@ @SECOND@"}, params=P
        )

        with self.assertRaises(errors.MissingParamsError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertEqual(
            str(caught.exception.args[0]),
            "required and not given: first, second",
        )

    def test_a_default_that_cannot_be_derived_is_given_instead(self) -> None:
        isolate_git(self, None)

        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@AUTHOR@"}, params=P)

        plan = make_plan(bootstrap, self.dest, {"author": "Bob"})

        self.assertEqual(contents(plan), {"a.txt": b"Bob"})

    def test_an_invalid_value_is_refused(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"})

        with self.assertRaises(errors.InvalidParamError) as caught:
            make_plan(bootstrap, self.dest, {"name": "../../etc"})

        self.assertEqual(caught.exception.name, "name")
        self.assertEqual(caught.exception.value, "../../etc")
        self.assertFalse(self.dest.exists())

    def test_a_value_is_checked_as_a_whole(self) -> None:
        bootstrap = make_bootstrap(self, {"@NAME@.txt": "a"})

        with self.assertRaises(errors.InvalidParamError):
            make_plan(bootstrap, self.dest, {"name": "order/../x"})

    def test_a_derived_value_cannot_be_given(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@CLASS_NAME@"})

        with self.assertRaises(errors.UnknownParamError) as caught:
            make_plan(bootstrap, self.dest, {"name": "x", "class_name": "Y"})

        self.assertEqual(caught.exception.names, ["class_name"])
        self.assertFalse(self.dest.exists())

    def test_a_param_that_nothing_uses_cannot_be_given(self) -> None:
        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        with self.assertRaises(errors.UnknownParamError) as caught:
            make_plan(bootstrap, self.dest, {"name": "x", "author": "me"})

        self.assertEqual(caught.exception.names, ["author"])

    def test_a_name_that_is_no_param_cannot_be_given(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"})

        with self.assertRaises(errors.UnknownParamError) as caught:
            make_plan(bootstrap, self.dest, {"name": "x", "colour": "red"})

        self.assertEqual(caught.exception.names, ["colour"])

    def test_an_undeclared_name_and_an_unused_one_are_listed_together(
        self,
    ) -> None:
        class P(NameParams, TstAuthor): ...

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        with self.assertRaises(errors.UnknownParamError) as caught:
            make_plan(
                bootstrap,
                self.dest,
                {"name": "x", "colour": "red", "author": "me"},
            )

        self.assertEqual(sorted(caught.exception.names), ["author", "colour"])
        self.assertFalse(self.dest.exists())

    def test_a_cycle_of_defaults_is_a_plain_bootstrap_error(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@A@"}, params=CyclicParams
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)
        self.assertFalse(self.dest.exists())

    def test_a_value_cannot_lead_out_of_the_destination(self) -> None:
        class P(Params):
            where = Param()

        bootstrap = make_bootstrap(self, {"@WHERE@/a.txt": "x"}, params=P)

        with self.assertRaises(errors.DestinationError) as caught:
            make_plan(bootstrap, self.dest, {"where": "../up"})

        self.assertIn("up", caught.exception.path)
        self.assertFalse(self.dest.exists())

    def test_an_absolute_value_leads_out_of_the_destination(self) -> None:
        class P(Params):
            where = Param()

        bootstrap = make_bootstrap(self, {"@WHERE@/a.txt": "x"}, params=P)

        with self.assertRaises(errors.DestinationError):
            make_plan(bootstrap, self.dest, {"where": "/etc"})

    def test_a_part_that_renders_to_nothing_is_an_error(self) -> None:
        class P(Params):
            where = Param("")

        bootstrap = make_bootstrap(self, {"@WHERE@/a.txt": "x"}, params=P)

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)

        self.assertFalse(self.dest.exists())

    def test_a_file_that_renders_to_nothing_is_an_error(self) -> None:
        class P(Params):
            nothing = Param("")

        bootstrap = make_bootstrap(self, {"@NOTHING@": "x"}, params=P)

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_two_files_with_one_destination_are_an_error(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "1", "a.txt.tmpl": "2"})

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)
        self.assertIn("a.txt", caught.exception.args[0])
        self.assertFalse(self.dest.exists())

    def test_a_dot_name_and_a_dotfile_with_one_destination_are_an_error(
        self,
    ) -> None:
        bootstrap = make_bootstrap(self, {"dot-x": "1", ".x": "2"})

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_two_rendered_names_with_one_destination_are_an_error(self) -> None:
        class P(Params):
            a = Param("same")
            b = Param("same")

        bootstrap = make_bootstrap(
            self, {"@A@.txt": "1", "@B@.txt": "2"}, params=P
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_a_path_under_a_file_is_an_error(self) -> None:
        class P(Params):
            where = Param("a")

        bootstrap = make_bootstrap(
            self, {"@WHERE@": "a file", "a/b.txt": "under it"}, params=P
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertIs(type(caught.exception), errors.BootstrapError)

        self.assertFalse(self.dest.exists())

    # -- the order of the errors -------------------------------------------

    def test_an_unknown_placeholder_comes_before_an_unknown_given_name(
        self,
    ) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "ok\n@X@\n"})

        with self.assertRaises(errors.UnknownPlaceholderError):
            make_plan(bootstrap, self.dest, {"name": "x", "colour": "red"})

    def test_an_unknown_placeholder_comes_before_a_missing_param(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@ @X@\n"})

        with self.assertRaises(errors.UnknownPlaceholderError):
            make_plan(bootstrap, self.dest, {})

    def test_the_first_unknown_placeholder_is_the_first_file_by_path(
        self,
    ) -> None:
        bootstrap = make_bootstrap(
            self,
            {
                "b.txt.tmpl": "@BEE@\n",
                "a.txt.tmpl": "ok\nok\n@AY@ @ZED@\n",
            },
        )

        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            make_plan(bootstrap, self.dest, {})

        self.assertEqual(caught.exception.where, "a.txt.tmpl")
        self.assertEqual(caught.exception.line, 3)
        self.assertEqual(caught.exception.name, "AY")

    def test_an_unknown_given_name_comes_before_a_missing_param(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"})

        with self.assertRaises(errors.UnknownParamError):
            make_plan(bootstrap, self.dest, {"colour": "red"})

    def test_a_missing_param_comes_before_an_invalid_value(self) -> None:
        class P(Params):
            first = Param()
            second = Param(pattern=r"[a-z]+")

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@FIRST@ @SECOND@"}, params=P
        )

        with self.assertRaises(errors.MissingParamsError):
            make_plan(bootstrap, self.dest, {"second": "BAD"})

    def test_an_invalid_value_comes_before_a_destination_outside(self) -> None:
        class P(Params):
            where = Param()
            bad = Param(pattern=r"[a-z]+")

        bootstrap = make_bootstrap(
            self, {"@WHERE@/a.txt.tmpl": "@BAD@"}, params=P
        )

        with self.assertRaises(errors.InvalidParamError):
            make_plan(bootstrap, self.dest, {"where": "../up", "bad": "BAD"})

    def test_a_destination_outside_comes_before_two_sources(self) -> None:
        class P(Params):
            where = Param()

        bootstrap = make_bootstrap(
            self,
            {"@WHERE@/a.txt": "1", "b.txt": "2", "b.txt.tmpl": "3"},
            params=P,
        )

        with self.assertRaises(errors.DestinationError):
            make_plan(bootstrap, self.dest, {"where": "../up"})


class SymlinkPlanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_a_symlink_to_a_file_is_planned_with_the_content_of_its_target(
        self,
    ) -> None:
        bootstrap = make_bootstrap(self, {"real.txt": "content\n"})
        os.symlink("real.txt", bootstrap.root / "alias.txt")

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(
            contents(plan),
            {"real.txt": b"content\n", "alias.txt": b"content\n"},
        )

    def test_a_symlink_to_a_directory_is_an_error_of_the_plan_and_of_describe(
        self,
    ) -> None:
        bootstrap = make_bootstrap(self, {"docs/a.md": "a"})
        os.symlink("docs", bootstrap.root / "linked-docs")

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})
        self.assertIn("linked-docs", str(caught.exception))
        with self.assertRaises(errors.BootstrapError) as caught:
            describe(bootstrap)
        self.assertIn("linked-docs", str(caught.exception))
        self.assertFalse(self.dest.exists())


class ApplyPlanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def plan(self, files: dict[str, bytes], mode: int = 0o644) -> Plan:
        return Plan(
            dest=self.dest,
            files=tuple(
                PlannedFile(self.dest / name, content, mode)
                for name, content in files.items()
            ),
        )

    def exist(self, name: str, content: bytes) -> None:
        write_files(self.dest, {name: content})

    def test_the_files_are_written_with_their_parents(self) -> None:
        apply_plan(self.plan({"a.txt": b"a", "d/e/b.bin": b"\x00\xff"}))

        self.assertEqual((self.dest / "a.txt").read_bytes(), b"a")
        self.assertEqual((self.dest / "d/e/b.bin").read_bytes(), b"\x00\xff")

    def test_the_bytes_are_written_as_they_are(self) -> None:
        apply_plan(self.plan({"a.txt": b"a\r\nb\n"}))

        self.assertEqual((self.dest / "a.txt").read_bytes(), b"a\r\nb\n")

    def test_the_executable_bit_is_written(self) -> None:
        apply_plan(self.plan({"run.sh": b"#!/bin/sh\n"}, mode=0o755))

        self.assertTrue(os.access(self.dest / "run.sh", os.X_OK))

    def test_an_empty_plan_writes_nothing(self) -> None:
        apply_plan(self.plan({}))

        written = list(self.dest.rglob("*")) if self.dest.exists() else []
        self.assertEqual(written, [])

    def test_the_conflicts_are_the_destinations_that_exist(self) -> None:
        self.exist("a.txt", b"old")
        plan = self.plan({"a.txt": b"new", "b.txt": b"new"})

        self.assertEqual(find_conflicts(plan), (self.dest / "a.txt",))

    def test_no_conflicts_when_nothing_exists(self) -> None:
        self.assertEqual(find_conflicts(self.plan({"a.txt": b"new"})), ())

    def test_an_existing_file_is_an_error_listing_them_all(self) -> None:
        self.exist("a.txt", b"old-a")
        self.exist("d/b.txt", b"old-b")
        plan = self.plan({"a.txt": b"new", "d/b.txt": b"new", "c.txt": b"new"})

        with self.assertRaises(errors.ConflictError) as caught:
            apply_plan(plan)

        self.assertEqual(
            sorted(caught.exception.paths),
            [self.dest / "a.txt", self.dest / "d" / "b.txt"],
        )

    def test_a_conflict_writes_nothing(self) -> None:
        self.exist("a.txt", b"old")
        plan = self.plan({"a.txt": b"new", "c.txt": b"new", "d/e.txt": b"new"})

        with self.assertRaises(errors.ConflictError):
            apply_plan(plan, OnConflict.ERROR)

        self.assertEqual((self.dest / "a.txt").read_bytes(), b"old")
        self.assertFalse((self.dest / "c.txt").exists())
        self.assertFalse((self.dest / "d").exists())

    def test_skip_keeps_the_existing_files_and_writes_the_rest(self) -> None:
        self.exist("a.txt", b"old")
        plan = self.plan({"a.txt": b"new", "c.txt": b"new"})

        apply_plan(plan, OnConflict.SKIP)

        self.assertEqual((self.dest / "a.txt").read_bytes(), b"old")
        self.assertEqual((self.dest / "c.txt").read_bytes(), b"new")

    def test_overwrite_replaces_the_existing_files(self) -> None:
        self.exist("a.txt", b"old")
        plan = self.plan({"a.txt": b"new", "c.txt": b"new"})

        apply_plan(plan, OnConflict.OVERWRITE)

        self.assertEqual((self.dest / "a.txt").read_bytes(), b"new")
        self.assertEqual((self.dest / "c.txt").read_bytes(), b"new")

    def test_the_conflict_mode_has_three_values(self) -> None:
        self.assertEqual(
            {mode.value for mode in OnConflict}, {"error", "skip", "overwrite"}
        )


class MakeAndApplyTestCase(unittest.TestCase):
    def test_a_plan_of_a_bootstrap_is_applied_as_planned(self) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@NAME@\n", "dot-x": "x\n"}
        )
        dest = make_tmp(self) / "out"

        apply_plan(make_plan(bootstrap, dest, {"name": "order"}))

        self.assertEqual((dest / "a.txt").read_text(), "order\n")
        self.assertEqual((dest / ".x").read_text(), "x\n")
        self.assertEqual(
            sorted(p.name for p in dest.iterdir()), [".x", "a.txt"]
        )


class ApplyPlanFailureTestCase(unittest.TestCase):
    """A failure while writing leaves the destination as it was."""

    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_a_directory_that_is_a_file_leaves_the_rest_unwritten(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a", "pkg/z.txt": "z"})
        write_files(self.dest, {"pkg": "i am a file"})
        plan = make_plan(bootstrap, self.dest, {})

        with self.assertRaises(errors.BootstrapError):
            apply_plan(plan)

        self.assertFalse((self.dest / "a.txt").exists())
        self.assertEqual((self.dest / "pkg").read_text(), "i am a file")

    def test_a_directory_where_a_file_goes_writes_nothing_with_force(
        self,
    ) -> None:
        bootstrap = make_bootstrap(
            self, {"a.txt": "new", "b.txt": "new", "z.txt": "new"}
        )
        write_files(self.dest, {"a.txt": "old"})
        (self.dest / "z.txt").mkdir()
        plan = make_plan(bootstrap, self.dest, {})

        with self.assertRaises(errors.BootstrapError) as caught:
            apply_plan(plan, OnConflict.OVERWRITE)

        self.assertIn("z.txt", str(caught.exception))
        self.assertEqual((self.dest / "a.txt").read_text(), "old")
        self.assertFalse((self.dest / "b.txt").exists())
        self.assertTrue((self.dest / "z.txt").is_dir())

    def test_a_destination_that_is_a_file_is_an_error(self) -> None:
        bootstrap = make_bootstrap(self, {"a.txt": "a"})
        write_files(self.dest.parent, {"out": "i am a file"})
        plan = make_plan(bootstrap, self.dest, {})

        with self.assertRaises(errors.BootstrapError):
            apply_plan(plan)

        self.assertEqual(self.dest.read_text(), "i am a file")


class ComputedFailureTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def test_a_computed_that_raises_in_strict_mode_is_a_bootstrap_error(
        self,
    ) -> None:
        class P(Params):
            python = Param("3")

            @computed
            def python_version_minor(self) -> str:
                return self.python.split(".")[1]

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@PYTHON_VERSION_MINOR@"}, params=P
        )

        with self.assertRaises(errors.BootstrapError) as caught:
            make_plan(bootstrap, self.dest, {})

        message = str(caught.exception)
        self.assertIn("python_version_minor", message)
        self.assertRegex(message, "IndexError|list index out of range")
        self.assertFalse(self.dest.exists())

    def test_the_same_computed_in_describe_is_not_an_error(self) -> None:
        class P(Params):
            python = Param("3")

            @computed
            def python_version_minor(self) -> str:
                return self.python.split(".")[1]

        bootstrap = make_bootstrap(
            self, {"a.txt.tmpl": "@PYTHON_VERSION_MINOR@"}, params=P
        )

        self.assertEqual(names(describe(bootstrap).optional), ["python"])


class AbsoluteValueTestCase(unittest.TestCase):
    def test_an_absolute_value_inside_dest_is_a_destination_error(self) -> None:
        class P(Params):
            where = Param()

        dest = make_tmp(self) / "out"
        bootstrap = make_bootstrap(self, {"@WHERE@/a.txt": "x"}, params=P)

        with self.assertRaises(errors.DestinationError):
            make_plan(bootstrap, dest, {"where": str(dest / "sub")})


class DeprecatedDiagnoseTestCase(unittest.TestCase):
    def test_a_deprecated_param_that_no_file_reads_is_not_unused(self) -> None:
        class P(NameParams):
            old = Param("x", deprecated="use @NEW@")

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ())

    def test_a_deprecated_computed_that_no_file_reads_is_not_unused(
        self,
    ) -> None:
        class P(NameParams):
            @computed(deprecated="use @NEW@")
            def old(self) -> str:
                return self.name

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ())

    def test_an_unmarked_unused_value_is_listed_beside_a_deprecated_one(
        self,
    ) -> None:
        class P(NameParams):
            old = Param("x", deprecated="use @NEW@")
            dead = Param("y")

            @computed
            def dead_too(self) -> str:
                return "v"

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ("dead", "dead_too"))

    def test_a_value_read_only_by_a_deprecated_unused_one_is_unused(
        self,
    ) -> None:
        class P(NameParams):
            base = Param("x")

            @computed(deprecated="use @NEW@")
            def old(self) -> str:
                return self.base * 2

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}, params=P)

        self.assertEqual(diagnose(bootstrap).unused_own, ("base",))

    def test_a_deprecated_value_that_a_file_reads_is_used(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        bootstrap = make_bootstrap(self, {"a.txt.tmpl": "@OLD@"}, params=P)

        diagnosis = diagnose(bootstrap)

        self.assertEqual((diagnosis.unknown, diagnosis.unused_own), ((), ()))


class DeprecatedPlanTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dest = make_tmp(self) / "out"

    def plan(
        self,
        files: dict[str, str | bytes],
        params: type[Params],
        given: dict[str, str] | None = None,
    ) -> Plan:
        bootstrap = make_bootstrap(self, files, params=params)
        return make_plan(bootstrap, self.dest, given or {})

    def test_a_plan_with_no_deprecated_value_has_no_warnings(self) -> None:
        plan = make_plan(
            make_bootstrap(self, {"a.txt.tmpl": "@NAME@"}),
            self.dest,
            {"name": "n"},
        )

        self.assertEqual(plan.warnings, ())
        self.assertEqual(Plan(self.dest, ()).warnings, ())

    def test_a_deprecated_param_named_in_a_template_is_one_warning(
        self,
    ) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        plan = self.plan({"a.txt.tmpl": "@OLD@"}, P)

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))
        self.assertIsInstance(plan.warnings, tuple)

    def test_a_deprecated_computed_named_in_a_template_is_one_warning(
        self,
    ) -> None:
        class P(Params):
            @computed(deprecated="use @NEW@")
            def old_name(self) -> str:
                return "v"

        plan = self.plan({"a.txt.tmpl": "@OLD_NAME@"}, P)

        self.assertEqual(
            plan.warnings, ("@OLD_NAME@ is deprecated: use @NEW@",)
        )

    def test_a_name_in_a_path_warns(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        plan = self.plan({"@OLD@/a.txt": "a"}, P)

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))

    def test_a_name_in_the_next_steps_warns(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        bootstrap = dataclasses.replace(
            make_bootstrap(self, {"a.txt": "a"}, params=P),
            next_steps="Wire @OLD@.",
        )

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))

    def test_many_uses_are_one_warning(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        bootstrap = dataclasses.replace(
            make_bootstrap(
                self,
                {
                    "@OLD@.txt": "a",
                    "a.txt.tmpl": "@OLD@ @OLD@",
                    "b.txt.tmpl": "@OLD@",
                },
                params=P,
            ),
            next_steps="Wire @OLD@.",
        )

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))

    def test_the_warnings_are_sorted_by_the_attribute_name(self) -> None:
        class P(Params):
            zeta = Param("z", deprecated="use @A@")
            alpha = Param("a", deprecated="use @B@")

            @computed(deprecated="use @C@")
            def mid(self) -> str:
                return "m"

        plan = self.plan({"a.txt.tmpl": "@ZETA@ @MID@ @ALPHA@"}, P)

        self.assertEqual(
            plan.warnings,
            (
                "@ALPHA@ is deprecated: use @B@",
                "@MID@ is deprecated: use @C@",
                "@ZETA@ is deprecated: use @A@",
            ),
        )

    def test_a_deprecated_value_that_nothing_names_gives_no_warning(
        self,
    ) -> None:
        class P(NameParams):
            old = Param("x", deprecated="use @NEW@")

            @computed(deprecated="use @NEW@")
            def old_too(self) -> str:
                return "v"

        plan = self.plan({"a.txt.tmpl": "@NAME@"}, P, {"name": "n"})

        self.assertEqual(plan.warnings, ())

    def test_a_value_read_only_by_a_default_or_a_computed_gives_no_warning(
        self,
    ) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

            @computed(deprecated="use @NEW@")
            def old_too(self) -> str:
                return "v"

            by_default = Param(lambda params: params.old + "!")

            @computed
            def by_computed(self) -> str:
                return self.old_too + "!"

        plan = self.plan({"a.txt.tmpl": "@BY_DEFAULT@ @BY_COMPUTED@"}, P)

        self.assertEqual(plan.warnings, ())
        self.assertEqual(contents(plan), {"a.txt": b"x! v!"})

    def test_a_given_deprecated_value_warns_and_is_used(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

        plan = self.plan({"a.txt.tmpl": "@OLD@"}, P, {"old": "given"})

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))
        self.assertEqual(contents(plan), {"a.txt": b"given"})

    def test_the_build_is_not_changed_by_the_marker(self) -> None:
        class Marked(Params):
            old = Param("x", pattern="[a-z]+", deprecated="use @NEW@")

        class Plain(Params):
            old = Param("x", pattern="[a-z]+")

        files: dict[str, str | bytes] = {"a.txt.tmpl": "@OLD@"}

        marked = self.plan(files, Marked, {"old": "abc"})
        plain = self.plan(files, Plain, {"old": "abc"})

        self.assertEqual(contents(marked), contents(plain))
        with self.assertRaises(errors.InvalidParamError):
            self.plan(files, Marked, {"old": "ABC"})

    def test_a_deprecated_value_of_an_include_named_by_the_includer_warns(
        self,
    ) -> None:
        purge_path_modules(self)
        bootstrap = load(FIXTURES / "deprecated_includer")

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.warnings, ("@OLD@ is deprecated: use @NEW@",))
        self.assertEqual(
            contents(plan), {"new.txt": b"fresh\n", "old.txt": b"legacy\n"}
        )

    def test_a_deprecated_value_of_an_include_that_nobody_names_is_quiet(
        self,
    ) -> None:
        purge_path_modules(self)
        bootstrap = load(FIXTURES / "deprecated_includee")

        plan = make_plan(bootstrap, self.dest, {})

        self.assertEqual(plan.warnings, ())

    def test_a_deprecated_param_that_no_file_names_is_not_an_option(
        self,
    ) -> None:
        class P(NameParams):
            old = Param("x", deprecated="use @NEW@")

        with self.assertRaises(errors.UnknownParamError) as caught:
            self.plan({"a.txt.tmpl": "@NAME@"}, P, {"name": "n", "old": "v"})

        self.assertIn("old", str(caught.exception))

    def test_a_deprecated_param_of_an_include_that_nobody_names_is_unknown(
        self,
    ) -> None:
        purge_path_modules(self)
        bootstrap = load(FIXTURES / "deprecated_includee")

        with self.assertRaises(errors.UnknownParamError):
            make_plan(bootstrap, self.dest, {"old": "v"})

    def test_each_warning_is_logged_at_warning_level(self) -> None:
        class P(Params):
            zeta = Param("z", deprecated="use @A@")
            alpha = Param("a", deprecated="use @B@")

        with self.assertLogs("py_bootstrap", level="WARNING") as logged:
            plan = self.plan({"a.txt.tmpl": "@ZETA@ @ALPHA@"}, P)

        warnings = [
            record
            for record in logged.records
            if record.levelno == logging.WARNING
        ]
        self.assertEqual(
            [record.getMessage() for record in warnings], list(plan.warnings)
        )
        self.assertEqual(len(plan.warnings), 2)

    def test_a_plan_with_no_warning_logs_none(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")
            fresh = Param("y")

        with self.assertNoLogs("py_bootstrap", level="WARNING"):
            self.plan({"a.txt.tmpl": "@FRESH@"}, P)
