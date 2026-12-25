import argparse
import contextlib
import io
import json
import unittest
from typing import Any

from py_bootstrap.cli.describing import (
    COMMAND,
    format_description,
    prepare_cli_parser,
    run,
)
from py_bootstrap.discovery import load
from tests.helpers import FIXTURES

ENTITY = str(FIXTURES / "entity")


def data(**changes: Any) -> dict[str, Any]:
    """A dict of `describe` with nothing to show, and `changes`."""
    base: dict[str, Any] = {
        "id": "a/b",
        "description": "Thing",
        "required": [],
        "optional": [],
        "files": [],
        "next_steps": [],
    }
    return {**base, **changes}


FULL = data(
    id="ingots/entity",
    description="An entity.\nSecond line.",
    required=[
        {"name": "name", "pattern": "[a-z]+", "cli_help": "kebab case"},
        {"name": "author_email", "pattern": "", "cli_help": "who writes"},
    ],
    optional=[
        {"name": "x", "pattern": "", "cli_help": "plain", "default": "d"},
        {
            "name": "python",
            "pattern": r"3\.\d+",
            "cli_help": "the version",
            "default": "3.13",
        },
        {"name": "year", "pattern": "", "cli_help": "derived", "default": None},
        {"name": "empty", "pattern": "", "cli_help": "none", "default": ""},
    ],
    files=["@PYTHON_NAME@.py", "docs/notes.txt"],
)


class FormatDescriptionTextTestCase(unittest.TestCase):
    def test_a_full_description(self) -> None:
        text = format_description(FULL, "text")

        self.assertEqual(
            text,
            "ingots/entity\n"
            "An entity.\n"
            "Second line.\n"
            "\n"
            "required:\n"
            "  --name          kebab case (pattern: [a-z]+)\n"
            "  --author-email  who writes\n"
            "\n"
            "optional:\n"
            "  --x       plain (default: 'd')\n"
            "  --python  the version (pattern: 3\\.\\d+) (default: '3.13')\n"
            "  --year    derived\n"
            "  --empty   none (default: '')\n"
            "\n"
            "files:\n"
            "  @PYTHON_NAME@.py\n"
            "  docs/notes.txt",
        )

    def test_there_is_no_trailing_newline(self) -> None:
        self.assertFalse(format_description(FULL, "text").endswith("\n"))
        self.assertFalse(format_description(FULL, "json").endswith("\n"))
        self.assertFalse(format_description(data(), "text").endswith("\n"))

    def test_nothing_to_show_is_the_id_and_the_description(self) -> None:
        text = format_description(data(), "text")

        self.assertEqual(text, "a/b\nThing")

    def test_empty_sections_are_left_out(self) -> None:
        text = format_description(data(files=["a.txt"]), "text")

        self.assertEqual(text, "a/b\nThing\n\nfiles:\n  a.txt")

    def test_a_section_after_an_empty_one_has_one_blank_line(self) -> None:
        text = format_description(
            data(
                optional=[
                    {
                        "name": "o",
                        "pattern": "",
                        "cli_help": "h",
                        "default": "v",
                    }
                ],
                files=["f"],
            ),
            "text",
        )

        self.assertEqual(
            text,
            "a/b\nThing\n\noptional:\n  --o  h (default: 'v')\n\nfiles:\n  f",
        )

    def test_the_names_are_padded_to_the_longest_of_their_section(
        self,
    ) -> None:
        text = format_description(
            data(
                required=[
                    {"name": "a", "pattern": "", "cli_help": "one"},
                    {"name": "long_name", "pattern": "", "cli_help": "two"},
                ],
                optional=[
                    {"name": "b", "pattern": "", "cli_help": "x", "default": ""}
                ],
            ),
            "text",
        )

        self.assertIn("  --a          one\n", text)
        self.assertIn("  --long-name  two\n", text)
        self.assertIn("  --b  x (default: '')", text)

    def test_a_name_is_shown_in_kebab_case(self) -> None:
        text = format_description(
            data(required=[{"name": "a_b_c", "pattern": "", "cli_help": "h"}]),
            "text",
        )

        self.assertIn("  --a-b-c  h", text)

    def test_the_description_is_shown_as_written(self) -> None:
        text = format_description(
            data(description="Title\n\n  indented \u2713"), "text"
        )

        self.assertEqual(text, "a/b\nTitle\n\n  indented \u2713")

    def test_no_text_is_the_bare_name_without_trailing_spaces(self) -> None:
        text = format_description(
            data(required=[{"name": "word", "pattern": "", "cli_help": ""}]),
            "text",
        )

        self.assertEqual(text, "a/b\nThing\n\nrequired:\n  --word")

    def test_a_bare_name_is_not_padded_beside_longer_ones(self) -> None:
        text = format_description(
            data(
                required=[
                    {"name": "w", "pattern": "", "cli_help": ""},
                    {"name": "longer", "pattern": "", "cli_help": "h"},
                ]
            ),
            "text",
        )

        self.assertEqual(text, "a/b\nThing\n\nrequired:\n  --w\n  --longer  h")

    def test_a_pattern_with_no_cli_help_follows_the_gap_alone(self) -> None:
        text = format_description(
            data(required=[{"name": "a", "pattern": "a*", "cli_help": ""}]),
            "text",
        )

        self.assertEqual(text, "a/b\nThing\n\nrequired:\n  --a  (pattern: a*)")

    def test_the_next_steps_come_last_in_a_section_of_their_own(self) -> None:
        text = format_description(
            data(files=["a.txt"], next_steps=["Wire the unit."]), "text"
        )

        self.assertEqual(
            text,
            "a/b\nThing\n\nfiles:\n  a.txt\n\nnext steps:\n  Wire the unit.",
        )

    def test_a_text_of_many_lines_is_indented_without_trailing_spaces(
        self,
    ) -> None:
        text = format_description(
            data(next_steps=["One:\n\n    two()\nthree"]), "text"
        )

        self.assertEqual(
            text, "a/b\nThing\n\nnext steps:\n  One:\n\n      two()\n  three"
        )

    def test_the_texts_of_the_chain_are_apart_by_a_blank_line(self) -> None:
        text = format_description(
            data(next_steps=["First.", "Second."]), "text"
        )

        self.assertEqual(
            text, "a/b\nThing\n\nnext steps:\n  First.\n\n  Second."
        )

    def test_no_next_steps_leave_out_the_section(self) -> None:
        self.assertNotIn("next steps", format_description(data(), "text"))

    def test_a_default_with_no_cli_help_follows_the_gap_alone(self) -> None:
        text = format_description(
            data(
                optional=[
                    {"name": "a", "pattern": "", "cli_help": "", "default": "x"}
                ]
            ),
            "text",
        )

        self.assertEqual(text, "a/b\nThing\n\noptional:\n  --a  (default: 'x')")

    def test_an_empty_description_is_the_id_alone(self) -> None:
        for description in ("", "\n"):
            with self.subTest(description=description):
                self.assertEqual(
                    format_description(data(description=description), "text"),
                    "a/b",
                )

    def test_an_empty_description_has_one_blank_line_before_a_section(
        self,
    ) -> None:
        text = format_description(data(description="", files=["f"]), "text")

        self.assertEqual(text, "a/b\n\nfiles:\n  f")

    def test_a_description_ending_in_a_newline_is_stripped_at_its_end(
        self,
    ) -> None:
        description = "Title\n\nMore.\n"

        text = format_description(
            data(description=description, files=["f"]), "text"
        )
        as_json = format_description(data(description=description), "json")

        self.assertEqual(text, "a/b\nTitle\n\nMore.\n\nfiles:\n  f")
        self.assertEqual(json.loads(as_json)["description"], description)

    def test_a_default_is_shown_as_its_repr_on_one_line(self) -> None:
        cases = {
            "x": "(default: 'x')",
            "": "(default: '')",
            "it's": '(default: "it\'s")',
            "a\nb": "(default: 'a\\nb')",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                text = format_description(
                    data(
                        optional=[
                            {
                                "name": "a",
                                "pattern": "",
                                "cli_help": "h",
                                "default": value,
                            }
                        ]
                    ),
                    "text",
                )

                self.assertEqual(
                    text, f"a/b\nThing\n\noptional:\n  --a  h {expected}"
                )

    def test_a_derived_default_shows_where_it_comes_from(self) -> None:
        text = format_description(
            data(
                optional=[
                    {
                        "name": "y",
                        "pattern": "p+",
                        "cli_help": "how",
                        "default": None,
                        "default_from": "git config user.name",
                    },
                    {
                        "name": "z",
                        "pattern": "",
                        "cli_help": "",
                        "default": None,
                        "default_from": "derived",
                    },
                ]
            ),
            "text",
        )

        self.assertIn(
            "  --y  how (pattern: p+) (default: git config user.name)", text
        )
        self.assertIn("  --z  (default: derived)", text)

    def test_a_derived_default_with_no_source_shows_no_default(self) -> None:
        text = format_description(
            data(
                optional=[
                    {
                        "name": "y",
                        "pattern": "p+",
                        "cli_help": "how",
                        "default": None,
                    }
                ]
            ),
            "text",
        )

        self.assertIn("  --y  how (pattern: p+)", text)
        self.assertNotIn("default", text)

    def test_a_reason_is_shown_after_the_help_of_a_required_param(
        self,
    ) -> None:
        text = format_description(
            data(
                required=[
                    {
                        "name": "author",
                        "pattern": "",
                        "cli_help": "who writes",
                        "reason": "git config user.name is not set",
                    },
                    {
                        "name": "name",
                        "pattern": "",
                        "cli_help": "",
                        "reason": None,
                    },
                ]
            ),
            "text",
        )

        self.assertIn(
            "  --author  who writes (required: git config user.name is not"
            " set)",
            text,
        )
        self.assertIn("  --name\n", text + "\n")
        self.assertNotIn("--name  ", text)

    def test_a_plain_default_keeps_its_repr_and_has_no_source(self) -> None:
        text = format_description(
            data(
                optional=[
                    {
                        "name": "x",
                        "pattern": "",
                        "cli_help": "plain",
                        "default": "d",
                        "default_from": None,
                    }
                ]
            ),
            "text",
        )

        self.assertIn("  --x  plain (default: 'd')", text)


class FormatDescriptionDeprecatedTestCase(unittest.TestCase):
    def test_the_line_of_a_deprecated_param_ends_with_its_reason(self) -> None:
        text = format_description(
            data(
                required=[
                    {
                        "name": "old",
                        "pattern": "[a-z]+",
                        "cli_help": "was it",
                        "reason": None,
                        "deprecated": "use @NEW@",
                    },
                    {
                        "name": "new",
                        "pattern": "",
                        "cli_help": "is it",
                        "reason": None,
                        "deprecated": None,
                    },
                ],
                optional=[
                    {
                        "name": "o",
                        "pattern": "",
                        "cli_help": "plain",
                        "default": "d",
                        "default_from": None,
                        "deprecated": "use @NEW@",
                    },
                    {
                        "name": "g",
                        "pattern": "",
                        "cli_help": "derived",
                        "default": None,
                        "default_from": "git config user.name",
                        "deprecated": "gone",
                    },
                    {
                        "name": "bare",
                        "pattern": "",
                        "cli_help": "",
                        "default": None,
                        "default_from": None,
                        "deprecated": "gone",
                    },
                ],
            ),
            "text",
        )

        self.assertEqual(
            text,
            "a/b\nThing\n\n"
            "required:\n"
            "  --old  was it (pattern: [a-z]+) (deprecated: use @NEW@)\n"
            "  --new  is it\n"
            "\n"
            "optional:\n"
            "  --o     plain (default: 'd') (deprecated: use @NEW@)\n"
            "  --g     derived (default: git config user.name)"
            " (deprecated: gone)\n"
            "  --bare  (deprecated: gone)",
        )

    def test_a_reason_of_a_required_param_comes_before_the_deprecation(
        self,
    ) -> None:
        text = format_description(
            data(
                required=[
                    {
                        "name": "author",
                        "pattern": "",
                        "cli_help": "who",
                        "reason": "git config user.name is not set",
                        "deprecated": "use @WHO@",
                    }
                ]
            ),
            "text",
        )

        self.assertIn(
            "  --author  who (required: git config user.name is not set)"
            " (deprecated: use @WHO@)",
            text,
        )


class FormatDescriptionJsonTestCase(unittest.TestCase):
    def test_json_is_the_dict_indented_by_two(self) -> None:
        text = format_description(FULL, "json")

        self.assertEqual(text, json.dumps(FULL, indent=2, ensure_ascii=False))
        self.assertEqual(json.loads(text), FULL)

    def test_json_keeps_non_ascii_text_raw_and_the_key_order(self) -> None:
        text = format_description(data(description="Caf\u00e9"), "json")

        self.assertIn("Caf\u00e9", text)
        self.assertNotIn("\\u00e9", text)
        self.assertEqual(
            list(json.loads(text)),
            [
                "id",
                "description",
                "required",
                "optional",
                "files",
                "next_steps",
            ],
        )

    def test_json_has_the_next_steps_last(self) -> None:
        loaded = json.loads(
            format_description(data(next_steps=["Wire @NAME@."]), "json")
        )

        self.assertEqual(list(loaded)[-1], "next_steps")
        self.assertEqual(loaded["next_steps"], ["Wire @NAME@."])

    def test_json_has_null_for_a_derived_default(self) -> None:
        text = format_description(FULL, "json")

        self.assertIn('"default": null', text)


class PrepareCliParserTestCase(unittest.TestCase):
    def parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog="describe", exit_on_error=False)
        prepare_cli_parser(parser, None)
        return parser

    def test_the_output_is_text_by_default(self) -> None:
        namespace = self.parser().parse_args(["x/y"])

        self.assertEqual(namespace.output, "text")
        self.assertEqual(namespace.reference, "x/y")

    def test_the_output_may_be_json(self) -> None:
        namespace = self.parser().parse_args(["--output", "json", "x/y"])

        self.assertEqual(namespace.output, "json")

    def test_another_output_is_a_usage_error(self) -> None:
        parser = argparse.ArgumentParser(prog="describe")
        prepare_cli_parser(parser, None)

        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args(["--output", "xml", "x/y"])

        self.assertEqual(caught.exception.code, 2)

    def test_no_reference_is_a_usage_error(self) -> None:
        parser = argparse.ArgumentParser(prog="describe")
        prepare_cli_parser(parser, None)

        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                parser.parse_args([])

        self.assertEqual(caught.exception.code, 2)

    def test_the_options_are_the_same_with_a_loaded_bootstrap(self) -> None:
        parser = argparse.ArgumentParser(prog="describe", exit_on_error=False)
        prepare_cli_parser(parser, load(ENTITY))

        namespace = parser.parse_args(["--output", "json", ENTITY])

        self.assertEqual(namespace.output, "json")
        self.assertFalse(hasattr(namespace, "name"))


class RunTestCase(unittest.TestCase):
    def run_command(self, output: str) -> tuple[int, str, str]:
        namespace = argparse.Namespace(output=output, reference=ENTITY)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run(namespace, load(ENTITY))
        return code, out.getvalue(), err.getvalue()

    def test_the_text_is_printed_with_one_newline_and_zero_is_returned(
        self,
    ) -> None:
        code, out, err = self.run_command("text")

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(
            out,
            "entity\n"
            "Entity of an ingot\n"
            "\n"
            "required:\n"
            "  --name  kebab or snake case "
            "(pattern: [a-z][a-z0-9]*([-_][a-z0-9]+)*)\n"
            "\n"
            "files:\n"
            "  .gitignore\n"
            "  @PYTHON_NAME@.py\n"
            "  README.md\n"
            "  docs/notes.txt\n",
        )

    def test_json_is_printed_with_one_newline(self) -> None:
        code, out, _ = self.run_command("json")

        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("}\n"))
        self.assertEqual(json.loads(out)["id"], "entity")
        self.assertEqual(json.loads(out)["files"][1], "@PYTHON_NAME@.py")


class CommandTestCase(unittest.TestCase):
    def test_the_command_needs_a_reference_and_has_a_help(self) -> None:
        self.assertTrue(COMMAND.needs_reference)
        self.assertTrue(COMMAND.cli_help)
        self.assertIs(COMMAND.prepare_cli_parser, prepare_cli_parser)
        self.assertIs(COMMAND.run, run)
