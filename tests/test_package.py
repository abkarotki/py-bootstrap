"""What the installed package must carry: the wheel test runs it too."""

import importlib.resources
import unittest


class PackageDataTestCase(unittest.TestCase):
    def test_the_package_says_it_is_typed(self) -> None:
        """Without `py.typed` a strict mypy of a consumer rejects every
        subclass of `Params`, and the wheel is where it goes missing."""
        marker = importlib.resources.files("py_bootstrap") / "py.typed"

        self.assertTrue(marker.is_file())
