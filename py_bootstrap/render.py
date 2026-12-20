"""Placeholders `@NAME@`.

- a placeholder is `@` + upper case, digits and `_` (a letter first) + `@`;
  anything else with an `@` is text (`@property`, `me@example.com`, `$@`);
- `@@` is a literal `@`;
- braces and everything else are text, nothing is escaped.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from py_bootstrap.errors import UnknownPlaceholderError
from py_bootstrap.params import Params

PLACEHOLDER = re.compile(r"@@|@([A-Z][A-Z0-9_]*)@")
DOT = "dot-"
SUFFIX = ".tmpl"


def scan(text: str) -> set[str]:
    """The names of the placeholders of a text, upper case; `@@` is none."""
    return {m.group(1) for m in PLACEHOLDER.finditer(text) if m.group(1)}


def render(text: str, values: Params, where: str = "") -> str:
    """Render a text; names are looked up in lower case.

    An unknown name is `UnknownPlaceholderError` with `where` and the line.
    A name that is declared but has no value propagates the
    `MissingValueError` of `values`.
    """
    declared = type(values).declared()

    def substitute(match: re.Match[str]) -> str:
        upper = match.group(1)
        if upper is None:
            return "@"
        name = upper.lower()
        if name not in declared:
            line = text.count("\n", 0, match.start()) + 1
            raise UnknownPlaceholderError(
                f"{where}:{line}: unknown placeholder {match.group(0)}",
                upper,
                where,
                line,
            )
        return values[name]

    return PLACEHOLDER.sub(substitute, text)


def resolve_parts(path: PurePosixPath) -> list[str]:
    """The parts of a path of a bootstrap with the `dot-` of each turned
    into a dot and the `.tmpl` of the last one stripped; placeholders stay
    as written."""
    parts = [
        "." + part[len(DOT) :] if part.startswith(DOT) else part
        for part in path.parts
    ]
    if parts and path.name.endswith(SUFFIX):
        parts[-1] = parts[-1].removesuffix(SUFFIX)
    return parts


def render_parts(path: PurePosixPath, values: Params, where: str) -> list[str]:
    """The rendered parts of `render_path`, kept apart: a part that renders
    to nothing stays an empty string here, and one that renders to
    `a/b` stays one part."""
    return [render(part, values, where) for part in resolve_parts(path)]


def render_path(
    path: PurePosixPath, values: Params, where: str
) -> PurePosixPath:
    """Render a path of a bootstrap into a path of the destination.

    A part beginning with `dot-` (in the path as written, before rendering)
    gets a leading dot instead, so a value of `dot-files` stays as it is;
    every part is rendered; the `.tmpl` of the last part is stripped.
    """
    return PurePosixPath(*render_parts(path, values, where))
