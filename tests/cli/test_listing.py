import json
import unittest

from py_bootstrap.cli.listing import format_listing
from py_bootstrap.discovery import Listed
from tests.helpers import FIXTURES

ENTITY = str(FIXTURES / "entity")
GIT = "[user]\n\tname = Ann Lee\n\temail = ann@example.com\n"


LISTED = [
    Listed("ingots/entity", "An entity of the ingots.", None),
    Listed("ingots/old", "", "no Params class in ingots.old"),
    Listed("x/y", "Short", None),
]


class FormatListingTestCase(unittest.TestCase):
    def test_a_line_per_entry_with_the_ids_padded_to_the_longest(self) -> None:
        text = format_listing(LISTED, "text")

        self.assertEqual(
            text,
            "ingots/entity  An entity of the ingots.\n"
            "ingots/old     BROKEN: no Params class in ingots.old\n"
            "x/y            Short",
        )

    def test_there_is_no_trailing_newline(self) -> None:
        self.assertFalse(format_listing(LISTED, "text").endswith("\n"))
        self.assertFalse(format_listing(LISTED, "json").endswith("\n"))

    def test_one_entry_has_the_id_two_spaces_and_the_description(self) -> None:
        text = format_listing([Listed("a/b", "Thing", None)], "text")

        self.assertEqual(text, "a/b  Thing")

    def test_a_broken_entry_has_the_reason_in_place_of_the_description(
        self,
    ) -> None:
        text = format_listing([Listed("ingots", "", "cannot import")], "text")

        self.assertEqual(text, "ingots  BROKEN: cannot import")

    def test_the_padding_follows_a_broken_entry_too(self) -> None:
        text = format_listing(
            [Listed("a", "", "why"), Listed("a/long", "D", None)], "text"
        )

        self.assertEqual(text, "a       BROKEN: why\na/long  D")

    def test_the_first_line_of_a_description_is_stripped_again(self) -> None:
        text = format_listing([Listed("a/b", "Title   \nmore", None)], "text")

        self.assertEqual(text, "a/b  Title")

    def test_the_first_line_of_a_reason_is_stripped_again(self) -> None:
        text = format_listing([Listed("a", "", "x  \ny")], "text")

        self.assertEqual(text, "a  BROKEN: x")

    def test_a_non_ascii_description_is_written_as_it_is(self) -> None:
        text = format_listing([Listed("a/b", "Caf\u00e9 \u2713", None)], "text")

        self.assertEqual(text, "a/b  Caf\u00e9 \u2713")

    def test_json_keeps_non_ascii_text_raw(self) -> None:
        text = format_listing([Listed("a/b", "Caf\u00e9 \u2713", None)], "json")

        self.assertIn("Caf\u00e9 \u2713", text)
        self.assertNotIn("\\u00e9", text)

    def test_a_description_is_cut_to_its_first_line_in_text(self) -> None:
        cases = {
            "First\nsecond": "a/b  First",
            "\nsecond": "a/b  second",
            "  x  \n": "a/b  x",
        }
        for description, expected in cases.items():
            with self.subTest(description=description):
                text = format_listing(
                    [Listed("a/b", description, None)], "text"
                )

                self.assertEqual(text, expected)

    def test_an_empty_description_is_the_bare_id_without_padding(self) -> None:
        for description in ("", "   \n"):
            with self.subTest(description=description):
                text = format_listing(
                    [
                        Listed("a/b", description, None),
                        Listed("a/longer", "D", None),
                    ],
                    "text",
                )

                self.assertEqual(text, "a/b\na/longer  D")

    def test_a_reason_is_cut_to_its_first_line_in_text_and_whole_in_json(
        self,
    ) -> None:
        entry = Listed("a/b", "", "cannot import a.b: boom\nline two")

        self.assertEqual(
            format_listing([entry], "text"),
            "a/b  BROKEN: cannot import a.b: boom",
        )
        self.assertEqual(
            json.loads(format_listing([entry], "json"))[0]["reason"],
            "cannot import a.b: boom\nline two",
        )

    def test_no_entry_is_an_empty_text(self) -> None:
        self.assertEqual(format_listing([], "text"), "")

    def test_the_order_of_the_entries_is_kept(self) -> None:
        text = format_listing(
            [Listed("b/x", "B", None), Listed("a/x", "A", None)], "text"
        )

        self.assertEqual(text, "b/x  B\na/x  A")

    def test_json_is_a_list_of_id_description_and_reason(self) -> None:
        text = format_listing(LISTED, "json")

        self.assertEqual(
            json.loads(text),
            [
                {
                    "id": "ingots/entity",
                    "description": "An entity of the ingots.",
                    "reason": None,
                },
                {
                    "id": "ingots/old",
                    "description": "",
                    "reason": "no Params class in ingots.old",
                },
                {"id": "x/y", "description": "Short", "reason": None},
            ],
        )

    def test_json_is_indented_by_two_with_null_for_no_reason(self) -> None:
        text = format_listing([Listed("a/b", "Thing", None)], "json")

        self.assertEqual(
            text,
            "[\n"
            "  {\n"
            '    "id": "a/b",\n'
            '    "description": "Thing",\n'
            '    "reason": null\n'
            "  }\n"
            "]",
        )

    def test_json_keeps_the_order_of_the_entries(self) -> None:
        text = format_listing(
            [Listed("b/x", "B", None), Listed("a/x", "A", None)], "json"
        )

        self.assertEqual([e["id"] for e in json.loads(text)], ["b/x", "a/x"])

    def test_json_of_no_entry_is_an_empty_list(self) -> None:
        self.assertEqual(format_listing([], "json"), "[]")

    def test_a_description_with_quotes_survives_json(self) -> None:
        text = format_listing([Listed("a/b", 'say "hi"\n', None)], "json")

        self.assertEqual(json.loads(text)[0]["description"], 'say "hi"\n')
