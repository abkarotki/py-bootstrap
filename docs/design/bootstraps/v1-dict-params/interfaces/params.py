"""Params: the values a bootstrap is built from.

A param is spelled `@NAME@` in a template, `--name` in the CLI, `name=` in
Python. The params of `build` are the placeholders the templates use
(see `plan.describe`); only a param with no default is required.
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Iterator, Union

Default = Union[str, Callable[["Values"], str], None]
"""A constant, a function of the other values, or `None`: required."""


@dataclass(frozen=True)
class Param:
    """The declaration of one param."""

    name: str
    """Snake case: `@AUTHOR_EMAIL@`, `--author-email`, `author_email=`."""

    default: Default = None
    """`None` makes it required. A function may read other values of
    `Values`; a function that raises `MissingValueError` makes it
    required too (`author` with no `git config`)."""

    pattern: str = ""
    """A regular expression the whole value must match; empty: any."""

    help: str = ""
    """One line, shown by `--help` and `describe`."""


class Values(Mapping[str, str]):
    """Lazy values of params: given, else derived, else an error.

    A default may read the others through the same object; a cycle is a
    `BootstrapError`. A given value is checked by its `pattern` when it is
    first read. Keys are the lower-case names of the params.
    """

    def __init__(
        self, params: Mapping[str, Param], given: Mapping[str, str]
    ) -> None:
        raise NotImplementedError

    def __getitem__(self, name: str) -> str:
        """The value; `MissingValueError` if there is none, `KeyError`
        if no such param is declared."""
        raise NotImplementedError

    def __iter__(self) -> Iterator[str]:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError


def builtin_params() -> dict[str, Param]:
    """The params every bootstrap has, by name.

    `name` (a kebab or snake case word) and derived from it `python_name`,
    `hyphen_name`, `upper_name`, `class_name`, `title`; `description`
    (empty); `author`, `author_email` (from `git config`); `year`;
    `python` (3.13), `python_major`, `python_minor`.
    """
    raise NotImplementedError


def git_config(key: str) -> Callable[[Values], str]:
    """A default read from `git config KEY`; none set: `MissingValueError`."""
    raise NotImplementedError


def pin(
    dist: str,
    version: Callable[[str], str] = importlib.metadata.version,
) -> Callable[[Values], str]:
    """A default: the range of the installed distribution `dist`.

    `1.2.3` gives `>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`; a
    pre-release or a local part is cut off; a version that is no release
    raises `MissingValueError`. `version` is the lookup, for tests.
    """
    raise NotImplementedError
