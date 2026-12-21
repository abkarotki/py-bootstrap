import argparse
import unittest

from py_bootstrap.cli.common import (
    get_option_name,
    read_params,
    regexp_validator,
)
from py_bootstrap.params import NameParams, Param, Params
from tests.helpers import FIXTURES

ENTITY = str(FIXTURES / "entity")
GIT = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"


class OptionTestCase(unittest.TestCase):
    def test_the_option_of_a_param(self) -> None:
        class P(Params):
            author_email = Param("x")
            name = Param("x")

        self.assertEqual(get_option_name(P.author_email.name), "--author-email")
        self.assertEqual(get_option_name(P.name.name), "--name")

    def test_the_given_are_the_options_that_were_set(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(
            name="order", author_email=None, dest=".", force=True
        )

        self.assertEqual(read_params(namespace, P.options()), {"name": "order"})

    def test_an_empty_string_is_given_and_kept(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(name="order", author_email="")

        self.assertEqual(
            read_params(namespace, P.options()),
            {"name": "order", "author_email": ""},
        )

    def test_an_option_that_is_not_in_the_namespace_is_not_given(self) -> None:
        class P(NameParams):
            author_email = Param("x")

        namespace = argparse.Namespace(author_email="a@b.c")

        self.assertEqual(
            read_params(namespace, P.options()), {"author_email": "a@b.c"}
        )

    def test_the_options_of_the_function_are_not_params(self) -> None:
        namespace = argparse.Namespace(dest="d", reference="x", dry_run=True)

        self.assertEqual(read_params(namespace, NameParams.options()), {})


class RegexpValidatorTestCase(unittest.TestCase):
    def test_a_value_that_matches_the_whole_is_returned(self) -> None:
        self.assertEqual(
            regexp_validator(NameParams.name.pattern, "random-fish"),
            "random-fish",
        )

    def test_a_value_that_matches_only_in_part_is_refused(self) -> None:
        for value in ("order/../x", "../../etc", "order-", "Order", ""):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError) as caught:
                    regexp_validator(NameParams.name.pattern, value)

                self.assertIn(NameParams.name.pattern, str(caught.exception))

    def test_an_alternation_is_matched_as_a_whole(self) -> None:
        self.assertEqual(regexp_validator("a|b", "a"), "a")
        self.assertEqual(regexp_validator("a|b", "b"), "b")
        for value in ("ax", "xb", "ab"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    regexp_validator("a|b", value)

    def test_an_empty_pattern_accepts_any_value(self) -> None:
        self.assertEqual(regexp_validator("", "../any thing"), "../any thing")
