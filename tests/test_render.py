import unittest
from pathlib import PurePosixPath

from py_bootstrap import errors
from py_bootstrap.params import NameParams, Param, Params
from py_bootstrap.render import render, render_path, scan


class Pair(Params):
    a = Param("1")
    b = Param("2")


class ScanTestCase(unittest.TestCase):
    def test_the_names_of_the_placeholders_in_upper_case(self) -> None:
        text = "@NAME@ and @CLASS_NAME@ and @PYTHON_VERSION_2@ and @NAME@"

        self.assertEqual(scan(text), {"NAME", "CLASS_NAME", "PYTHON_VERSION_2"})

    def test_what_is_not_a_placeholder_is_text(self) -> None:
        for text in (
            "@property",
            "me@example.com",
            "$@",
            "@echo",
            "@a@",
            "@1A@",
            "@_A@",
            "@@",
            "@",
            "@ A @",
            "@A B@",
            "${{ matrix.python }} {name} {{ name }}",
        ):
            with self.subTest(text=text):
                self.assertEqual(scan(text), set())

    def test_a_doubled_at_is_an_escape_not_a_placeholder(self) -> None:
        self.assertEqual(scan("@@X@@"), set())

    def test_placeholders_next_to_each_other(self) -> None:
        self.assertEqual(scan("@A@@B@@A@"), {"A", "B"})


class RenderTestCase(unittest.TestCase):
    def test_a_placeholder_is_replaced_by_the_value_of_its_param(self) -> None:
        self.assertEqual(render("a=@A@, b=@B@", Pair()), "a=1, b=2")

    def test_a_given_value_is_used(self) -> None:
        self.assertEqual(render("@A@", Pair({"a": "x"})), "x")

    def test_a_derived_value_is_replaced_too(self) -> None:
        params = NameParams({"name": "random-fish"})

        self.assertEqual(
            render("class @CLASS_NAME@", params), "class RandomFish"
        )

    def test_the_same_placeholder_twice_and_next_to_another(self) -> None:
        self.assertEqual(render("@A@@B@@A@", Pair()), "121")

    def test_what_is_not_a_placeholder_stays(self) -> None:
        text = "@property\nmail me@example.com\n@echo\n$@\n@a@\n"

        self.assertEqual(render(text, Pair()), text)

    def test_a_doubled_at_is_one_at(self) -> None:
        self.assertEqual(render("a@@b @@X@@", Pair()), "a@b @X@")

    def test_the_text_of_a_makefile_and_of_a_workflow_needs_no_escape(
        self,
    ) -> None:
        text = "x:\n\t@echo $@ @@ done\n${{ matrix.python }} {a} {{ b }}\n"

        self.assertEqual(
            render(text, Pair()),
            "x:\n\t@echo $@ @ done\n${{ matrix.python }} {a} {{ b }}\n",
        )

    def test_the_line_ends_are_kept(self) -> None:
        self.assertEqual(render("@A@\r\n@B@\r\n", Pair()), "1\r\n2\r\n")

    def test_a_value_is_not_rendered_again(self) -> None:
        class P(Params):
            free = Param()

        self.assertEqual(
            render("@FREE@", P({"free": "@FREE@ @@"})), "@FREE@ @@"
        )

    def test_an_unknown_placeholder_names_the_file_and_the_line(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            render("ok\n@X@\n", Pair(), "x.txt")

        error = caught.exception
        self.assertIn("x.txt:2: unknown placeholder @X@", error.args[0])
        self.assertEqual(error.name, "X")
        self.assertEqual(error.where, "x.txt")
        self.assertEqual(error.line, 2)

    def test_the_first_unknown_placeholder_is_reported(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            render("@A@\n\n@Y@ @X@\n", Pair(), "x.txt")

        self.assertEqual(caught.exception.name, "Y")
        self.assertEqual(caught.exception.line, 3)

    def test_the_attributes_of_params_are_not_placeholders(self) -> None:
        for text in ("@OPTIONS@", "@DECLARED@", "@ACCESSED@", "@MISSING@"):
            with self.subTest(text=text):
                with self.assertRaises(errors.UnknownPlaceholderError):
                    render(text, Pair(), "x.txt")

    def test_a_declared_name_with_no_value_is_a_missing_value(self) -> None:
        with self.assertRaises(errors.MissingValueError) as caught:
            render("class @CLASS_NAME@", NameParams(), "x.txt")

        self.assertEqual(caught.exception.name, "name")


class RenderPathTestCase(unittest.TestCase):
    def render(self, path: str, **given: str) -> PurePosixPath:
        class P(NameParams):
            free = Param("")

        return render_path(PurePosixPath(path), P(given), path)

    def test_a_path_without_markers_is_the_same(self) -> None:
        self.assertEqual(
            self.render("docs/readme.md"), PurePosixPath("docs/readme.md")
        )

    def test_the_names_of_the_parts_are_rendered(self) -> None:
        self.assertEqual(
            self.render("@PYTHON_NAME@/__init__.py.tmpl", name="random-fish"),
            PurePosixPath("random_fish/__init__.py"),
        )

    def test_dot_is_a_leading_dot(self) -> None:
        self.assertEqual(
            self.render("dot-gitignore"), PurePosixPath(".gitignore")
        )
        self.assertEqual(
            self.render("dot-github/workflows/ci.yml.tmpl"),
            PurePosixPath(".github/workflows/ci.yml"),
        )

    def test_dot_is_taken_from_the_path_as_written_not_from_a_value(
        self,
    ) -> None:
        self.assertEqual(
            self.render("@NAME@/x.txt", name="dot-files"),
            PurePosixPath("dot-files/x.txt"),
        )

    def test_dot_before_a_placeholder(self) -> None:
        self.assertEqual(
            self.render("dot-@NAME@/x.txt", name="tool"),
            PurePosixPath(".tool/x.txt"),
        )

    def test_the_tmpl_of_the_last_part_alone_is_stripped(self) -> None:
        self.assertEqual(
            self.render("a.tmpl/b.txt.tmpl"), PurePosixPath("a.tmpl/b.txt")
        )
        self.assertEqual(self.render("x.tmpl.tmpl"), PurePosixPath("x.tmpl"))
        self.assertEqual(self.render("a.txt"), PurePosixPath("a.txt"))

    def test_a_doubled_at_in_a_path_is_one_at(self) -> None:
        self.assertEqual(self.render("a@@b.txt"), PurePosixPath("a@b.txt"))

    def test_an_unknown_placeholder_in_a_path_names_the_file(self) -> None:
        with self.assertRaises(errors.UnknownPlaceholderError) as caught:
            self.render("@NOPE@/a.txt")

        self.assertEqual(caught.exception.where, "@NOPE@/a.txt")
