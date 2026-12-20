"""Errors of the tool.

Every error the user can cause is a `BootstrapError`: the CLI prints its
message and exits with a non-zero code, the API raises it. Anything else is
a bug of the tool.
"""

from __future__ import annotations

from pathlib import Path


class BootstrapError(Exception):
    """The base of the errors a user can cause."""


class UnknownBootstrapError(BootstrapError):
    """The id names no bootstrap (`domain/name`), or is not of that form."""

    id: str


class BrokenBootstrapError(BootstrapError):
    """A bootstrap or its domain cannot be loaded; `reason` says why.

    Raised only for the target of a command: a broken plugin does not
    break the commands of the others.
    """

    id: str
    reason: str


class IncludeError(BootstrapError):
    """A cycle of `INCLUDES`, an unknown include, or two includes that
    bring one path while the includer has no file of its own there."""

    path: Path | None


class UnknownPlaceholderError(BootstrapError):
    """A template uses `@NAME@` that is not a param.

    `where` is the path of the file in the bootstrap, `line` is 1-based;
    both are in the message: `a.txt:2: unknown placeholder @X@`.
    """

    name: str
    where: str
    line: int


class MissingParamsError(BootstrapError):
    """Required params were not given; `names` lists all of them."""

    names: list[str]


class MissingValueError(BootstrapError):
    """A default cannot be derived (no `git config`, a cycle, no release).

    Inside `Values` it means "ask the user"; outside, it is the error of a
    value that is neither given nor derivable.
    """

    name: str


class InvalidParamError(BootstrapError):
    """A given value does not match the `pattern` of its param."""

    name: str
    value: str


class DestinationError(BootstrapError):
    """A rendered path leaves the destination (`--where ../up`)."""

    path: str


class ConflictError(BootstrapError):
    """Files exist and the conflict mode is `ERROR`; `paths` lists all."""

    paths: list[Path]
