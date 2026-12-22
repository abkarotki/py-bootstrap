"""The example bootstrap that the package ships: `examples/hello`.

It is found through the real entry point (the package declares it), so
these tests also prove that the wheel carries its files.
"""

import unittest

from py_bootstrap import build, describe, list_bootstraps
from py_bootstrap.cli.parsers import COMMANDS
from py_bootstrap.testing import BootstrapContractMixin, built

ID = "examples/hello"
PARAMS = {"name": "cheatsheet"}


class ExamplesContractTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "examples"
    PARAMS = {ID: PARAMS}


class HelloTestCase(unittest.TestCase):
    def test_it_is_listed_with_a_description(self) -> None:
        listed = {item.id: item for item in list_bootstraps()}
        self.assertIn(ID, listed)
        self.assertTrue(listed[ID].description)
        self.assertIsNone(listed[ID].reason)

    def test_it_asks_only_for_a_name(self) -> None:
        info = describe(ID)
        self.assertEqual([p["name"] for p in info["required"]], ["name"])
        self.assertEqual(info["optional"], [])

    def test_a_file_per_command_and_no_other(self) -> None:
        """A new command with no page here breaks the build, not the docs."""
        with built(ID, PARAMS) as root:
            pages = sorted(p.name for p in (root / "commands").iterdir())
        self.assertEqual(pages, sorted(f"{name}.md" for name in COMMANDS))

    def test_each_page_describes_its_command(self) -> None:
        with built(ID, PARAMS) as root:
            for name, command in COMMANDS.items():
                with self.subTest(command=name):
                    text = (root / "commands" / f"{name}.md").read_text()
                    self.assertTrue(text.startswith(f"# `{name}`"))
                    self.assertIn(f"bootstrap {name}", text)
                    self.assertIn(command.cli_help, text.lower())

    def test_the_readme_names_the_project_and_each_command(self) -> None:
        with built(ID, PARAMS) as root:
            text = (root / "README.md").read_text()
        self.assertIn("Cheatsheet", text)
        for name in COMMANDS:
            self.assertIn(f"commands/{name}.md", text)

    def test_it_builds_into_a_directory(self) -> None:
        with built(ID, PARAMS) as root:
            dest = root / "out"
            plan = build(ID, dest, **PARAMS)
            self.assertTrue((dest / "README.md").is_file())
            self.assertEqual(len(plan.files), len(list(dest.rglob("*.md"))))
