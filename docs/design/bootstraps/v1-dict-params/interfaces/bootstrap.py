"""The model of a bootstrap, read from its directory: data, and the
functions that read it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from py_bootstrap.params import Param


@dataclass(frozen=True)
class SourceFile:
    """A file of a bootstrap, before rendering."""

    path: PurePosixPath
    """Relative to the bootstrap root, as written (`dot-`, `@NAME@`)."""

    source: Path
    """Where the bytes are."""

    owner: str
    """The id of the bootstrap it comes from (itself or an include)."""


@dataclass(frozen=True)
class Bootstrap:
    """A directory of files with a descriptor (`__init__.py`)."""

    id: str
    """`domain/name`; for a bootstrap loaded by a path, its directory name."""

    root: Path

    description: str
    """`DESCRIPTION` of the descriptor; required."""

    params: tuple[Param, ...] = ()
    """`PARAMS`: what is not built in; domain params are added by the
    loader."""

    includes: tuple[Bootstrap, ...] = ()
    """`INCLUDES`, resolved, in order."""


def is_template(path: PurePosixPath) -> bool:
    """Only `*.tmpl` is rendered; the rest is copied as bytes."""
    raise NotImplementedError


def collect_params(bootstrap: Bootstrap) -> dict[str, Param]:
    """Built in, then those of the includes in order, then own."""
    raise NotImplementedError


def collect_files(bootstrap: Bootstrap) -> dict[PurePosixPath, SourceFile]:
    """All files by path, `__init__.py` and `__pycache__` left out.

    A file of the bootstrap wins over an included one; two includes with
    one path and no file of its own there: `IncludeError`.
    """
    raise NotImplementedError
