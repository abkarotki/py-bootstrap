"""Placeholders `@NAME@`.

- a placeholder is `@` + upper case, digits and `_` (a letter first) + `@`;
  anything else with an `@` is text (`@property`, `me@example.com`, `$@`);
- `@@` is a literal `@`;
- braces and everything else are text, nothing is escaped.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import PurePosixPath


def scan(text: str) -> set[str]:
    """The names of the placeholders of a text, upper case; `@@` is none."""
    raise NotImplementedError


def render(text: str, values: Mapping[str, str], where: str = "") -> str:
    """Render a text; names are looked up in lower case.

    An unknown name is `UnknownPlaceholderError` with `where` and the line.
    A name that is declared but has no value propagates the
    `MissingValueError` of `values`.
    """
    raise NotImplementedError


def render_path(
    path: PurePosixPath, values: Mapping[str, str], where: str
) -> PurePosixPath:
    """Render a path of a bootstrap into a path of the destination.

    Every part is rendered; a part beginning with `dot-` gets a leading
    dot instead; the `.tmpl` of the last part is stripped.
    """
    raise NotImplementedError
