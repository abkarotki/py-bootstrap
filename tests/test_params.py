import copy
import importlib.metadata
import os
import subprocess
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from unittest import mock

from py_bootstrap import errors
from py_bootstrap.params import (
    UNDEFINED,
    NameParams,
    Param,
    Params,
    Undefined,
    check_value,
    computed,
    git_config,
    pin,
)
from tests.helpers import (
    TstAuthor,
    TstDescription,
    TstPython,
    chdir,
    isolate_git,
    make_tmp,
)

GIT_CONFIG = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"


class DeclarationTestCase(unittest.TestCase):
    def test_a_param_knows_its_name_from_the_class(self) -> None:
        class P(Params):
            author_email = Param("x", pattern="[a-z]+", cli_help="who")

        self.assertEqual(P.author_email.name, "author_email")
        self.assertEqual(P.author_email.default, "x")
        self.assertEqual(P.author_email.pattern, "[a-z]+")
        self.assertEqual(P.author_email.cli_help, "who")

    def test_the_class_gives_the_declaration_not_the_value(self) -> None:
        self.assertIsInstance(NameParams.name, Param)
        self.assertIsInstance(NameParams.python_name, computed)

    def test_declared_has_params_and_derived_values_inherited_too(
        self,
    ) -> None:
        class P(NameParams, TstDescription):
            extra = Param("x")

        declared = P.declared()

        self.assertEqual(
            set(declared),
            {
                "name",
                "python_name",
                "hyphen_name",
                "upper_name",
                "class_name",
                "title",
                "description",
                "extra",
            },
        )
        self.assertIsInstance(declared["name"], Param)
        self.assertIsInstance(declared["title"], computed)

    def test_options_are_the_params_alone(self) -> None:
        class P(NameParams, TstDescription): ...

        self.assertEqual(set(P.options()), {"name", "description"})
        for option in P.options().values():
            self.assertIsInstance(option, Param)

    def test_a_subclass_overrides_a_param_and_a_computed(self) -> None:
        class P(NameParams):
            name = Param("fixed", pattern=r"[a-z]+")

            @computed
            def class_name(self) -> str:
                return "My" + self.title.replace(" ", "")

        params = P()

        self.assertEqual(params.name, "fixed")
        self.assertEqual(params.class_name, "MyFixed")
        self.assertEqual(params.python_name, "fixed")

    def test_the_mixins_compose(self) -> None:
        class P(NameParams, TstAuthor, TstPython): ...

        self.assertEqual(
            set(P.options()), {"name", "author", "author_email", "python"}
        )


class ValueTestCase(unittest.TestCase):
    def test_a_given_value_wins_over_the_default(self) -> None:
        class P(Params):
            colour = Param("red")

        self.assertEqual(P({"colour": "blue"}).colour, "blue")

    def test_a_constant_default(self) -> None:
        class P(Params):
            colour = Param("red")

        self.assertEqual(P().colour, "red")

    def test_a_default_is_a_function_of_the_params(self) -> None:
        class P(Params):
            colour = Param("red")
            shade = Param(lambda params: "dark " + params.colour)

        self.assertEqual(P().shade, "dark red")
        self.assertEqual(P({"colour": "blue"}).shade, "dark blue")

    def test_a_required_param_that_is_not_given_is_missing(self) -> None:
        class P(Params):
            owner = Param()

        with self.assertRaises(errors.MissingValueError) as caught:
            P().owner

        self.assertEqual(caught.exception.name, "owner")

    def test_a_default_that_raises_bare_gets_the_name_of_its_param(
        self,
    ) -> None:
        def nothing(params: Params) -> str:
            raise errors.MissingValueError()

        class P(Params):
            owner = Param(nothing)

        with self.assertRaises(errors.MissingValueError) as caught:
            P().owner

        self.assertEqual(caught.exception.name, "owner")

    def test_a_default_that_reads_a_missing_param_keeps_that_name(
        self,
    ) -> None:
        class P(Params):
            base = Param()
            derived = Param(lambda params: params.base + "!")

        with self.assertRaises(errors.MissingValueError) as caught:
            P().derived

        self.assertEqual(caught.exception.name, "base")

    def test_a_cycle_of_defaults_is_a_plain_bootstrap_error(self) -> None:
        class P(Params):
            a = Param(lambda params: params.b)
            b = Param(lambda params: params.a)

        with self.assertRaises(errors.BootstrapError) as caught:
            P().a

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_a_computed_is_cached_and_a_computed_not_read_is_not_run(
        self,
    ) -> None:
        calls: list[str] = []

        class P(Params):
            @computed
            def once(self) -> str:
                calls.append("once")
                return "x"

            @computed
            def never(self) -> str:
                calls.append("never")
                return "y"

        params = P()
        params.once
        params.once

        self.assertEqual(calls, ["once"])

    def test_a_default_is_cached(self) -> None:
        calls: list[str] = []

        def default(params: Params) -> str:
            calls.append("called")
            return "x"

        class P(Params):
            a = Param(default)

        params = P()
        params.a
        params.a

        self.assertEqual(calls, ["called"])

    def test_params_read_by_name(self) -> None:
        params = NameParams({"name": "random-fish"})

        self.assertEqual(params["name"], "random-fish")
        self.assertEqual(params["class_name"], "RandomFish")

    def test_reading_a_name_the_class_does_not_have_is_a_key_error(
        self,
    ) -> None:
        params = NameParams({"name": "x"})

        for name in ("nothing", "accessed", "missing", "options", "NAME"):
            with self.subTest(name=name):
                with self.assertRaises(KeyError):
                    params[name]

    def test_a_missing_value_by_name_is_a_missing_value_error(self) -> None:
        with self.assertRaises(errors.MissingValueError) as caught:
            NameParams()["class_name"]

        self.assertEqual(caught.exception.name, "name")

    def test_accessed_has_every_name_read_derived_ones_included(self) -> None:
        params = NameParams({"name": "random-fish"})

        params.upper_name

        self.assertTrue(
            {"upper_name", "python_name", "name"} <= params.accessed
        )
        self.assertNotIn("title", params.accessed)


class GivenTestCase(unittest.TestCase):
    def test_a_given_name_that_is_no_option_is_refused(self) -> None:
        with self.assertRaises(errors.UnknownParamError) as caught:
            NameParams({"name": "x", "colour": "red"})

        self.assertEqual(caught.exception.names, ["colour"])

    def test_a_derived_value_cannot_be_given(self) -> None:
        with self.assertRaises(errors.UnknownParamError) as caught:
            NameParams({"name": "x", "class_name": "Y"})

        self.assertEqual(caught.exception.names, ["class_name"])

    def test_every_unknown_name_is_listed(self) -> None:
        with self.assertRaises(errors.UnknownParamError) as caught:
            NameParams({"b": "1", "a": "2", "name": "x"})

        self.assertEqual(sorted(caught.exception.names), ["a", "b"])


class PatternTestCase(unittest.TestCase):
    def test_check_value_returns_a_value_that_matches(self) -> None:
        self.assertEqual(
            check_value(NameParams.name, "random-fish"), "random-fish"
        )

    def test_check_value_matches_the_whole_value(self) -> None:
        for value in ("order/../x", "../../etc", "order-", "Order", "", "a b"):
            with self.subTest(value=value):
                with self.assertRaises(errors.InvalidParamError) as caught:
                    check_value(NameParams.name, value)

                self.assertEqual(caught.exception.name, "name")
                self.assertEqual(caught.exception.value, value)

    def test_check_value_with_no_pattern_accepts_any_value(self) -> None:
        class P(Params):
            free = Param("")

        self.assertEqual(check_value(P.free, ""), "")
        self.assertEqual(
            check_value(P.free, "../any thing @"), "../any thing @"
        )

    def test_a_given_value_is_checked_when_read(self) -> None:
        with self.assertRaises(errors.InvalidParamError) as caught:
            NameParams({"name": "../../etc"}).name

        self.assertEqual(caught.exception.name, "name")
        self.assertEqual(caught.exception.value, "../../etc")

    def test_a_given_value_is_not_checked_until_it_is_read(self) -> None:
        params = NameParams({"name": "../../etc"})

        self.assertIsInstance(params, NameParams)

    def test_a_derived_value_is_checked_by_the_pattern_of_its_param(
        self,
    ) -> None:
        with self.assertRaises(errors.InvalidParamError):
            NameParams({"name": "order/../x"}).class_name

    def test_a_default_is_checked_too(self) -> None:
        class P(Params):
            colour = Param("RED", pattern=r"[a-z]+")
            shade = Param(lambda params: "Dark", pattern=r"[a-z]+")

        for name in ("colour", "shade"):
            with self.subTest(name=name):
                with self.assertRaises(errors.InvalidParamError) as caught:
                    P()[name]

                self.assertEqual(caught.exception.name, name)

    def test_an_alternation_is_matched_as_a_whole_not_per_branch(self) -> None:
        class P(Params):
            kind = Param("ab", pattern=r"a|b")
            other = Param(lambda params: "ax", pattern=r"a|b")

        self.assertEqual(check_value(P.kind, "a"), "a")
        self.assertEqual(check_value(P.kind, "b"), "b")
        with self.assertRaises(errors.InvalidParamError):
            check_value(P.kind, "ax")
        with self.assertRaises(errors.InvalidParamError):
            check_value(P.kind, "ab")
        self.assertEqual(P({"kind": "b"}).kind, "b")
        with self.assertRaises(errors.InvalidParamError):
            P({"kind": "ax"}).kind
        with self.assertRaises(errors.InvalidParamError):
            P().kind
        with self.assertRaises(errors.InvalidParamError):
            P().other

    def test_an_alternation_default_that_matches_is_accepted(self) -> None:
        class P(Params):
            kind = Param("b", pattern=r"a|b")

        self.assertEqual(P().kind, "b")

    def test_the_pattern_is_checked_whole(self) -> None:
        self.assertEqual(TstPython({"python": "3.14"}).python, "3.14")
        for value in ("2.7", "3.x", "3", "3.13.1", "x3.13"):
            with self.subTest(value=value):
                with self.assertRaises(errors.InvalidParamError):
                    TstPython({"python": value}).python


class NameParamsTestCase(unittest.TestCase):
    def test_what_is_derived_from_a_kebab_name(self) -> None:
        params = NameParams({"name": "random-fish"})

        self.assertEqual(params.name, "random-fish")
        self.assertEqual(params.python_name, "random_fish")
        self.assertEqual(params.hyphen_name, "random-fish")
        self.assertEqual(params.upper_name, "RANDOM_FISH")
        self.assertEqual(params.class_name, "RandomFish")
        self.assertEqual(params.title, "Random Fish")

    def test_what_is_derived_from_a_snake_name(self) -> None:
        params = NameParams({"name": "random_fish"})

        self.assertEqual(params.python_name, "random_fish")
        self.assertEqual(params.hyphen_name, "random-fish")
        self.assertEqual(params.upper_name, "RANDOM_FISH")
        self.assertEqual(params.class_name, "RandomFish")
        self.assertEqual(params.title, "Random Fish")

    def test_what_is_derived_from_one_word(self) -> None:
        params = NameParams({"name": "order"})

        self.assertEqual(params.python_name, "order")
        self.assertEqual(params.class_name, "Order")
        self.assertEqual(params.title, "Order")

    def test_the_names_that_pass_the_pattern(self) -> None:
        for value in ("a", "order", "a1", "random-fish", "a_b-c2"):
            with self.subTest(value=value):
                self.assertEqual(NameParams({"name": value}).name, value)

    def test_the_names_that_do_not_pass_the_pattern(self) -> None:
        for value in ("1a", "-a", "a--b", "a-", "A", "a b", "a/b", "..", "a.b"):
            with self.subTest(value=value):
                with self.assertRaises(errors.InvalidParamError):
                    NameParams({"name": value}).name


class GitConfigTestCase(unittest.TestCase):
    def test_the_value_of_the_current_configuration(self) -> None:
        isolate_git(self, GIT_CONFIG)

        self.assertEqual(git_config("user.name")(Params()), "Ann Lee")
        self.assertEqual(git_config("user.email")(Params()), "ann@example.com")

    def test_a_key_that_is_not_set_is_missing(self) -> None:
        isolate_git(self, GIT_CONFIG)

        with self.assertRaises(errors.MissingValueError):
            git_config("no.such.key")(Params())

    def test_an_empty_value_is_missing(self) -> None:
        isolate_git(self, "[user]\n\tname =\n")

        with self.assertRaises(errors.MissingValueError):
            git_config("user.name")(Params())

    def test_no_git_is_missing(self) -> None:
        isolate_git(self, GIT_CONFIG)
        empty = make_tmp(self)
        self.enterContext(mock.patch.dict(os.environ, {"PATH": str(empty)}))

        with self.assertRaises(errors.MissingValueError):
            git_config("user.name")(Params())

    def test_the_configuration_of_the_current_directory_is_read(self) -> None:
        isolate_git(self, GIT_CONFIG)
        local = make_tmp(self)
        subprocess.run(["git", "init", "-q"], cwd=local, check=True)
        subprocess.run(
            ["git", "config", "user.name", "Local Lee"], cwd=local, check=True
        )
        chdir(self, local)

        self.assertEqual(git_config("user.name")(Params()), "Local Lee")

    def test_the_author_comes_from_git_config(self) -> None:
        isolate_git(self, GIT_CONFIG)

        params = TstAuthor()

        self.assertEqual(params.author, "Ann Lee")
        self.assertEqual(params.author_email, "ann@example.com")

    def test_the_author_given_wins_over_git_config(self) -> None:
        isolate_git(self, GIT_CONFIG)

        self.assertEqual(TstAuthor({"author": "Bob"}).author, "Bob")

    def test_the_author_is_required_with_no_git_config(self) -> None:
        isolate_git(self, None)

        with self.assertRaises(errors.MissingValueError) as caught:
            TstAuthor().author

        self.assertEqual(caught.exception.name, "author")

    def test_the_author_given_needs_no_git_config(self) -> None:
        isolate_git(self, None)

        params = TstAuthor({"author": "Bob", "author_email": "b@example.com"})

        self.assertEqual(params.author, "Bob")
        self.assertEqual(params.author_email, "b@example.com")


class SilentTestCase(unittest.TestCase):
    def test_undefined_is_a_string_of_its_own_type(self) -> None:
        self.assertIsInstance(UNDEFINED, str)
        self.assertIsInstance(UNDEFINED, Undefined)

    def test_a_missing_value_is_undefined_and_its_root_is_noted(self) -> None:
        params = NameParams(silent=True)

        value = params["name"]

        self.assertIs(value, UNDEFINED)
        self.assertEqual(params.missing, ["name"])

    def test_a_derived_value_of_a_missing_param_goes_on(self) -> None:
        params = NameParams(silent=True)

        value = params["class_name"]

        self.assertIsInstance(value, str)
        self.assertEqual(params.missing, ["name"])
        self.assertTrue({"class_name", "name"} <= params.accessed)

    def test_a_computed_that_reads_two_options_shows_both(self) -> None:
        class P(Params):
            first = Param()
            second = Param()
            third = Param("kept")

            @computed
            def both(self) -> str:
                return self.first + self.second + self.third

        params = P(silent=True)

        params["both"]

        self.assertEqual(params.missing, ["first", "second"])
        self.assertTrue({"both", "first", "second", "third"} <= params.accessed)

    def test_a_computed_that_fails_on_undefined_is_undefined(self) -> None:
        class P(NameParams):
            @computed
            def number(self) -> str:
                return str(int(self.name))

        params = P(silent=True)

        self.assertIs(params["number"], UNDEFINED)
        self.assertEqual(params.missing, ["name"])

    def test_a_computed_that_raises_in_strict_mode_is_not_undefined(
        self,
    ) -> None:
        class P(NameParams):
            @computed
            def number(self) -> str:
                return str(int(self.name))

        with self.assertRaises(ValueError):
            P({"name": "x"})["number"]

    def test_a_cycle_of_defaults_is_a_plain_bootstrap_error_when_silent(
        self,
    ) -> None:
        class P(Params):
            a = Param(lambda params: params.b)
            b = Param(lambda params: params.a)

        with self.assertRaises(errors.BootstrapError) as caught:
            P(silent=True)["a"]

        self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_a_default_that_reads_a_missing_param_notes_that_param(
        self,
    ) -> None:
        class P(Params):
            base = Param()
            derived = Param(lambda params: params.base + "!")

        params = P(silent=True)

        params["derived"]

        self.assertEqual(params.missing, ["base"])

    def test_a_default_that_cannot_be_derived_is_undefined(self) -> None:
        isolate_git(self, None)
        params = TstAuthor(silent=True)

        self.assertIs(params["author"], UNDEFINED)
        self.assertIs(params["author_email"], UNDEFINED)
        self.assertEqual(params.missing, ["author", "author_email"])

    def test_a_given_value_is_read_and_not_missing(self) -> None:
        params = NameParams({"name": "random-fish"}, silent=True)

        self.assertEqual(params["class_name"], "RandomFish")
        self.assertEqual(params.missing, [])

    def test_a_silent_instance_checks_no_pattern(self) -> None:
        params = NameParams({"name": "../../etc"}, silent=True)

        self.assertEqual(params["name"], "../../etc")

    def test_a_param_with_a_default_is_not_missing(self) -> None:
        params = TstPython(silent=True)

        params["python_version_minor"]

        self.assertEqual(params.missing, [])
        self.assertTrue({"python_version_minor", "python"} <= params.accessed)

    def test_the_strict_mode_is_the_default(self) -> None:
        with self.assertRaises(errors.MissingValueError):
            NameParams()["name"]


class SilentGapsTestCase(unittest.TestCase):
    def test_a_cycle_through_a_computed_is_an_error_when_silent(self) -> None:
        class P(Params):
            a = Param(lambda params: params.c)

            @computed
            def c(self) -> str:
                return self.a

        for name in ("a", "c"):
            with self.subTest(start=name):
                with self.assertRaises(errors.BootstrapError) as caught:
                    P(silent=True)[name]

                self.assertIs(type(caught.exception), errors.BootstrapError)

    def test_a_root_read_by_two_computeds_is_noted_once(self) -> None:
        class P(Params):
            base = Param()

            @computed
            def one(self) -> str:
                return self.base + "1"

            @computed
            def two(self) -> str:
                return self.base + "2"

        params = P(silent=True)

        params["one"]
        params["two"]

        self.assertEqual(params.missing, ["base"])


class GitConfigNotUtf8TestCase(unittest.TestCase):
    def setUp(self) -> None:
        isolate_git(self, None)
        Path(os.environ["GIT_CONFIG_GLOBAL"]).write_bytes(
            b"[user]\n\tname = \xff\xfe\n"
        )

    def test_strict_mode_gives_a_value_or_a_missing_value(self) -> None:
        try:
            value = TstAuthor()["author"]
        except errors.MissingValueError:
            return
        except UnicodeDecodeError:
            self.fail("git config that is not UTF-8 crashed")

        self.assertIsInstance(value, str)

    def test_silent_mode_never_crashes(self) -> None:
        try:
            value = TstAuthor(silent=True)["author"]
        except UnicodeDecodeError:
            self.fail("git config that is not UTF-8 crashed")

        self.assertIsInstance(value, str)

    def test_the_default_function_gives_a_value_or_a_missing_value(
        self,
    ) -> None:
        try:
            value = git_config("user.name")(Params())
        except errors.MissingValueError:
            return
        except UnicodeDecodeError:
            self.fail("git config that is not UTF-8 crashed")

        self.assertIsInstance(value, str)


def fixed(version: str) -> Callable[[str], str]:
    """A lookup of versions that gives `version` for any distribution."""
    return lambda dist: version


class PinTestCase(unittest.TestCase):
    def test_a_release_is_pinned_to_its_minor(self) -> None:
        cases = {
            "1.2.3": ">=1.2.3,<1.3",
            "0.11.0": ">=0.11.0,<0.12",
            "10.20.30": ">=10.20.30,<10.21",
        }

        for version, expected in cases.items():
            with self.subTest(version=version):
                default = pin("kit", version=fixed(version))

                self.assertEqual(default(Params()), expected)

    def test_a_pre_post_or_local_release_is_pinned_as_the_release(
        self,
    ) -> None:
        for version in ("1.2.3rc1", "1.2.3.post1", "1.2.3+local"):
            with self.subTest(version=version):
                default = pin("kit", version=fixed(version))

                self.assertEqual(default(Params()), ">=1.2.3,<1.3")

    def test_the_lookup_gets_the_name_of_the_distribution(self) -> None:
        asked: list[str] = []

        def lookup(dist: str) -> str:
            asked.append(dist)
            return "1.2.3"

        pin("my-kit", version=lookup)(Params())

        self.assertEqual(asked, ["my-kit"])

    def test_a_version_that_is_no_release_is_missing(self) -> None:
        for version in ("dev", "1.2"):
            with self.subTest(version=version):
                default = pin("kit", version=fixed(version))

                with self.assertRaises(errors.MissingValueError) as caught:
                    default(Params())

                self.assertIn("release", str(caught.exception))
                self.assertIn(version, str(caught.exception))
                self.assertNotIn("not installed", str(caught.exception))

    def test_a_distribution_that_is_not_installed_is_missing(self) -> None:
        def lookup(dist: str) -> str:
            raise importlib.metadata.PackageNotFoundError(dist)

        with self.assertRaises(errors.MissingValueError) as caught:
            pin("no-such-dist", version=lookup)(Params())

        self.assertIn("no-such-dist", str(caught.exception))
        self.assertIn("not installed", str(caught.exception))
        self.assertNotIn("release", str(caught.exception))

    def test_the_option_wins_over_the_pin(self) -> None:
        class KitParams(Params):
            kit = Param(default=pin("kit", version=lambda dist: "1.2.3"))

        self.assertEqual(KitParams().kit, ">=1.2.3,<1.3")
        self.assertEqual(KitParams({"kit": ">=2"}).kit, ">=2")

    def test_a_missing_pin_is_a_required_param(self) -> None:
        def lookup(dist: str) -> str:
            raise importlib.metadata.PackageNotFoundError(dist)

        class KitParams(Params):
            kit = Param(default=pin("kit", version=lookup))

        with self.assertRaises(errors.MissingValueError) as caught:
            KitParams().kit
        silent = KitParams(silent=True)
        silent.kit

        self.assertEqual(caught.exception.name, "kit")
        self.assertEqual(silent.missing, ["kit"])
        self.assertEqual(KitParams({"kit": ">=2"}).kit, ">=2")


class DefaultFromTestCase(unittest.TestCase):
    def test_a_constant_and_a_required_param_have_no_source(self) -> None:
        self.assertIsNone(Param("x").default_from)
        self.assertIsNone(Param("").default_from)
        self.assertIsNone(Param().default_from)

    def test_a_function_is_derived(self) -> None:
        self.assertEqual(Param(lambda params: "x").default_from, "derived")

    def test_git_config_names_its_key(self) -> None:
        self.assertEqual(
            Param(git_config("user.name")).default_from,
            "git config user.name",
        )

    def test_pin_names_its_distribution(self) -> None:
        self.assertEqual(
            Param(pin("kit")).default_from, "the installed version of kit"
        )


class ReasonsTestCase(unittest.TestCase):
    def test_a_default_that_cannot_be_derived_gives_its_reason(self) -> None:
        isolate_git(self, None)

        silent = TstAuthor(silent=True)
        silent.author

        self.assertEqual(silent.missing, ["author"])
        self.assertEqual(
            silent.reasons, {"author": "git config user.name is not set"}
        )

    def test_a_missing_pin_gives_its_reason(self) -> None:
        def lookup(dist: str) -> str:
            raise importlib.metadata.PackageNotFoundError(dist)

        class KitParams(Params):
            kit = Param(default=pin("kit", version=lookup))

        silent = KitParams(silent=True)
        silent.kit

        self.assertEqual(
            silent.reasons,
            {"kit": "kit is not installed, so it cannot be pinned"},
        )

    def test_a_required_param_has_no_reason(self) -> None:
        class P(Params):
            first = Param()

        silent = P(silent=True)
        silent.first

        self.assertEqual(silent.missing, ["first"])
        self.assertEqual(silent.reasons, {})

    def test_the_root_of_a_chain_gives_its_reason(self) -> None:
        isolate_git(self, None)

        class P(Params):
            author = Param(git_config("user.name"))

            @computed
            def signature(self) -> str:
                return f"by {self.author}"

        silent = P(silent=True)
        silent.signature

        self.assertEqual(silent.missing, ["author"])
        self.assertEqual(
            silent.reasons, {"author": "git config user.name is not set"}
        )

    def test_nothing_is_missing_so_there_is_no_reason(self) -> None:
        isolate_git(self, GIT_CONFIG)

        silent = TstAuthor(silent=True)
        silent.author

        self.assertEqual(silent.reasons, {})


class PinThroughParamTestCase(unittest.TestCase):
    def test_a_default_that_pins_a_missing_distribution_says_so(self) -> None:
        class KitParams(Params):
            kit = Param(lambda params: pin("not-installed-dist-xyz")(params))

        with self.assertRaises(errors.MissingValueError) as caught:
            KitParams().kit

        message = str(caught.exception)
        self.assertIn("not installed", message)
        self.assertIn("not-installed-dist-xyz", message)
        self.assertEqual(caught.exception.name, "kit")
        self.assertIsInstance(
            caught.exception.__cause__, errors.MissingValueError
        )

    def test_a_derived_value_that_pins_a_missing_distribution_says_so(
        self,
    ) -> None:
        class KitParams(Params):
            @computed
            def kit(self) -> str:
                return pin("not-installed-dist-xyz")(self)

        with self.assertRaises(errors.MissingValueError) as caught:
            KitParams().kit

        self.assertIn("not installed", str(caught.exception))
        self.assertIn("not-installed-dist-xyz", str(caught.exception))


def an_int(params: Params) -> Any:
    """A default function that returns what it must not."""
    return 3


class NonStrValueTestCase(unittest.TestCase):
    """A derived value that is no `str` is the fault of the bootstrap, found
    where it is made: a plain `BootstrapError` naming it and its type."""

    def assert_plain_error(self, caught: Any, *names: str) -> None:
        self.assertIs(type(caught.exception), errors.BootstrapError)
        for name in names:
            self.assertIn(name, str(caught.exception))

    def test_a_computed_that_returns_an_int_is_an_error(self) -> None:
        class P(Params):
            @computed
            def count(self) -> str:
                return cast(str, 3)

        with self.assertRaises(errors.BootstrapError) as caught:
            P().count

        self.assert_plain_error(caught, "count", "int")

    def test_a_computed_that_returns_an_int_is_an_error_when_silent(
        self,
    ) -> None:
        class P(Params):
            @computed
            def count(self) -> str:
                return cast(str, 3)

        with self.assertRaises(errors.BootstrapError) as caught:
            P(silent=True)["count"]

        self.assert_plain_error(caught, "count", "int")

    def test_a_computed_that_returns_none_is_an_error(self) -> None:
        class P(Params):
            @computed
            def count(self) -> str:
                return cast(str, None)

        with self.assertRaises(errors.BootstrapError) as caught:
            P().count

        self.assert_plain_error(caught, "count", "None")

    def test_a_default_that_returns_an_int_is_an_error(self) -> None:
        class P(Params):
            count = Param(an_int)

        with self.assertRaises(errors.BootstrapError) as caught:
            P().count

        self.assert_plain_error(caught, "count", "int")

    def test_a_default_that_returns_an_int_is_an_error_when_silent(
        self,
    ) -> None:
        class P(Params):
            count = Param(an_int)

        with self.assertRaises(errors.BootstrapError) as caught:
            P(silent=True)["count"]

        self.assert_plain_error(caught, "count", "int")

    def test_a_default_that_returns_an_int_with_a_pattern_is_an_error(
        self,
    ) -> None:
        class P(Params):
            count = Param(an_int, pattern=r"\d+")

        with self.assertRaises(errors.BootstrapError) as caught:
            P().count

        self.assert_plain_error(caught, "count", "int")

    def test_a_computed_that_returns_a_str_subclass_is_valid(self) -> None:
        class Tag(str):
            pass

        class P(Params):
            @computed
            def tag(self) -> str:
                return Tag("t")

        self.assertEqual(P().tag, "t")

    def test_a_computed_that_returns_undefined_stays_undefined_when_silent(
        self,
    ) -> None:
        class P(Params):
            name = Param()

            @computed
            def same(self) -> str:
                return self.name

        self.assertIs(P(silent=True)["same"], UNDEFINED)

    def test_a_computed_that_fails_on_undefined_is_still_undefined(
        self,
    ) -> None:
        class P(Params):
            name = Param()

            @computed
            def number(self) -> str:
                return str(int(self.name))

        self.assertIs(P(silent=True)["number"], UNDEFINED)


class DeprecatedTestCase(unittest.TestCase):
    BAD_REASONS: list[Any] = ["", "   ", "\t\n", 5, b"use @NEW@", ["use"]]

    def test_a_computed_may_be_called_with_a_reason(self) -> None:
        class P(Params):
            base = Param("x")

            @computed(deprecated="use @NEW@")
            def old(self) -> str:
                return self.base * 2

        self.assertIsInstance(P.old, computed)
        self.assertEqual(P.old.deprecated, "use @NEW@")
        self.assertEqual(P().old, "xx")

    def test_a_computed_survives_a_copy_with_its_reason_and_function(
        self,
    ) -> None:
        class P(Params):
            @computed(deprecated="use @NEW@")
            def old(self) -> str:
                return "v"

            @computed
            def fresh(self) -> str:
                return "w"

        for name, reason in (("old", "use @NEW@"), ("fresh", None)):
            attr = cast(computed, P.declared()[name])
            for copied in (copy.copy(attr), copy.deepcopy(attr)):
                with self.subTest(name=name):
                    self.assertIsInstance(copied, computed)
                    self.assertEqual(copied.deprecated, reason)
                    self.assertIs(copied.func, attr.func)
                    self.assertEqual(copied.name, name)

    def test_a_bare_computed_is_not_deprecated(self) -> None:
        class P(Params):
            @computed
            def fresh(self) -> str:
                return "v"

        self.assertIsInstance(P.fresh, computed)
        self.assertIsNone(P.fresh.deprecated)
        self.assertEqual(P().fresh, "v")

    def test_a_computed_called_with_nothing_is_a_type_error(self) -> None:
        with self.assertRaises(TypeError):
            cast(Any, computed)()

    def test_a_computed_with_a_bad_reason_is_a_bootstrap_error(self) -> None:
        for reason in self.BAD_REASONS:
            with self.subTest(reason=reason):
                with self.assertRaises(errors.BootstrapError) as caught:

                    class P(Params):
                        @computed(deprecated=reason)
                        def stale_value(self) -> str:
                            return "v"

                self.assertIn("stale_value", str(caught.exception))

    def test_a_param_has_a_reason_or_none(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")
            fresh = Param("y")

        self.assertEqual(P.old.deprecated, "use @NEW@")
        self.assertIsNone(P.fresh.deprecated)
        self.assertIsNone(NameParams.name.deprecated)

    def test_the_reason_of_a_param_is_keyword_only(self) -> None:
        with self.assertRaises(TypeError):
            cast(Any, Param)("x", "[a-z]+", "help", "use @NEW@")
        with self.assertRaises(TypeError):
            cast(Any, Param)("x", "[a-z]+", "help", "text", "use @NEW@")

    def test_a_param_with_a_bad_reason_is_a_bootstrap_error(self) -> None:
        for reason in self.BAD_REASONS:
            with self.subTest(reason=reason):
                with self.assertRaises(errors.BootstrapError) as caught:

                    class P(Params):
                        stale_value = Param("x", deprecated=reason)

                self.assertIn("stale_value", str(caught.exception))

    def test_a_deprecated_param_is_read_as_any_other(self) -> None:
        class P(Params):
            old = Param("abc", pattern="[a-z]+", deprecated="use @NEW@")

        self.assertEqual(P().old, "abc")
        self.assertEqual(P({"old": "xyz"}).old, "xyz")
        self.assertEqual(P.old.default, "abc")
        self.assertEqual(P.old.pattern, "[a-z]+")
        with self.assertRaises(errors.InvalidParamError):
            P({"old": "NO"}).old

    def test_a_deprecated_param_without_a_default_is_required(self) -> None:
        class P(Params):
            old = Param(deprecated="use @NEW@")

        with self.assertRaises(errors.MissingValueError):
            P().old
        self.assertEqual(P({"old": "v"}).old, "v")

    def test_a_deprecated_param_is_an_option_of_the_class(self) -> None:
        class P(Params):
            old = Param("x", deprecated="use @NEW@")

            @computed(deprecated="use @NEW@")
            def old_too(self) -> str:
                return "v"

        self.assertIn("old", P.options())
        self.assertNotIn("old_too", P.options())
        self.assertIn("old_too", P.declared())
