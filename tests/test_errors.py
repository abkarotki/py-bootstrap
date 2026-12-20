import pickle
import unittest
from pathlib import Path

from py_bootstrap import errors


class ErrorsTestCase(unittest.TestCase):
    def roundtrip(self, error: Exception) -> Exception:
        return pickle.loads(pickle.dumps(error))

    def test_every_error_is_a_bootstrap_error(self) -> None:
        for cls in (
            errors.UnknownBootstrapError,
            errors.BrokenBootstrapError,
            errors.IncludeError,
            errors.UnknownPlaceholderError,
            errors.MissingParamsError,
            errors.MissingValueError,
            errors.UnknownParamError,
            errors.InvalidParamError,
            errors.DestinationError,
            errors.ConflictError,
        ):
            with self.subTest(cls=cls.__name__):
                self.assertTrue(issubclass(cls, errors.BootstrapError))

    def test_the_message_is_the_first_argument(self) -> None:
        error = errors.BootstrapError("something failed")

        self.assertEqual(str(error), "something failed")
        self.assertEqual(error.args[0], "something failed")

    def test_the_text_of_every_error_is_its_message_alone(self) -> None:
        cases: list[errors.BootstrapError] = [
            errors.BootstrapError("m"),
            errors.UnknownBootstrapError("m", "a/b"),
            errors.BrokenBootstrapError("m", "a/b", "why"),
            errors.IncludeError("m", Path("x")),
            errors.IncludeError("m", None),
            errors.UnknownPlaceholderError("m", "X", "a.txt.tmpl", 3),
            errors.MissingParamsError("m", ["a", "b"]),
            errors.MissingValueError("m", "a"),
            errors.MissingValueError("m"),
            errors.UnknownParamError("m", ["a"]),
            errors.InvalidParamError("m", "a", "v"),
            errors.DestinationError("m", "../x"),
            errors.ConflictError("m", [Path("/a")]),
        ]

        for error in cases:
            with self.subTest(cls=type(error).__name__, args=error.args):
                self.assertEqual(str(error), "m")

    def test_unknown_bootstrap_error_has_the_id(self) -> None:
        error = errors.UnknownBootstrapError("no such", "py/library")

        self.assertEqual(error.id, "py/library")
        self.assertEqual(error.args[0], "no such")

    def test_broken_bootstrap_error_has_the_id_and_the_reason(self) -> None:
        error = errors.BrokenBootstrapError("broken", "py/library", "boom")

        self.assertEqual(error.id, "py/library")
        self.assertEqual(error.reason, "boom")

    def test_include_error_has_the_path_or_none(self) -> None:
        self.assertEqual(
            errors.IncludeError("clash", Path("a/b.txt")).path, Path("a/b.txt")
        )
        self.assertIsNone(errors.IncludeError("cycle", None).path)

    def test_unknown_placeholder_error_has_the_place(self) -> None:
        error = errors.UnknownPlaceholderError(
            "a.txt:2: unknown placeholder @X@", "X", "a.txt.tmpl", 2
        )

        self.assertEqual(error.name, "X")
        self.assertEqual(error.where, "a.txt.tmpl")
        self.assertEqual(error.line, 2)

    def test_missing_params_error_lists_the_names(self) -> None:
        error = errors.MissingParamsError("missing", ["author", "name"])

        self.assertEqual(error.names, ["author", "name"])

    def test_missing_value_error_may_be_bare_and_has_no_name(self) -> None:
        error = errors.MissingValueError()

        self.assertIsNone(error.name)

    def test_missing_value_error_with_a_message_only_has_no_name(self) -> None:
        self.assertIsNone(errors.MissingValueError("no git config").name)

    def test_missing_value_error_has_the_name(self) -> None:
        error = errors.MissingValueError("no git config", "author")

        self.assertEqual(error.name, "author")

    def test_unknown_param_error_lists_the_names(self) -> None:
        error = errors.UnknownParamError("not options", ["colour", "size"])

        self.assertEqual(error.names, ["colour", "size"])

    def test_invalid_param_error_has_the_name_and_the_value(self) -> None:
        error = errors.InvalidParamError("bad", "name", "../../etc")

        self.assertEqual(error.name, "name")
        self.assertEqual(error.value, "../../etc")

    def test_destination_error_has_the_path(self) -> None:
        error = errors.DestinationError("outside", "../up/a.txt")

        self.assertEqual(error.path, "../up/a.txt")

    def test_conflict_error_lists_the_paths(self) -> None:
        paths = [Path("/d/a.txt"), Path("/d/b.txt")]
        error = errors.ConflictError("exist", paths)

        self.assertEqual(error.paths, paths)

    def test_the_errors_survive_a_pickle_with_their_data(self) -> None:
        cases: list[errors.BootstrapError] = [
            errors.UnknownBootstrapError("m", "a/b"),
            errors.BrokenBootstrapError("m", "a/b", "why"),
            errors.IncludeError("m", Path("x")),
            errors.UnknownPlaceholderError("m", "X", "a.txt", 3),
            errors.MissingParamsError("m", ["a", "b"]),
            errors.MissingValueError("m", "a"),
            errors.UnknownParamError("m", ["a"]),
            errors.InvalidParamError("m", "a", "v"),
            errors.DestinationError("m", "../x"),
            errors.ConflictError("m", [Path("/a")]),
        ]
        reads = {
            errors.UnknownBootstrapError: lambda e: (e.id,),
            errors.BrokenBootstrapError: lambda e: (e.id, e.reason),
            errors.IncludeError: lambda e: (e.path,),
            errors.UnknownPlaceholderError: lambda e: (
                e.name,
                e.where,
                e.line,
            ),
            errors.MissingParamsError: lambda e: (e.names,),
            errors.MissingValueError: lambda e: (e.name,),
            errors.UnknownParamError: lambda e: (e.names,),
            errors.InvalidParamError: lambda e: (e.name, e.value),
            errors.DestinationError: lambda e: (e.path,),
            errors.ConflictError: lambda e: (e.paths,),
        }

        for error in cases:
            with self.subTest(cls=type(error).__name__):
                copy = self.roundtrip(error)

                self.assertIs(type(copy), type(error))
                self.assertEqual(copy.args, error.args)
                read = reads[type(error)]
                self.assertEqual(read(copy), read(error))
