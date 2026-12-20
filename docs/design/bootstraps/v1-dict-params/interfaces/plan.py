"""From a bootstrap and the params to the files; nothing is written before
the whole plan is known and checked."""

from __future__ import annotations

import enum
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.params import Param


@dataclass(frozen=True)
class Described:
    """What a bootstrap asks for; the data of `describe`."""

    required: tuple[Param, ...]
    """No default and no derivation: must be given."""

    optional: tuple[Param, ...]
    """A default exists; may be given."""

    files: tuple[str, ...]
    """The paths of the files, as written, sorted."""


def describe(bootstrap: Bootstrap) -> Described:
    """The params of a bootstrap are the placeholders its templates and
    paths use; a declared param nothing uses is not among them.

    A placeholder that is not a param is `UnknownPlaceholderError`.
    """
    raise NotImplementedError


class OnConflict(enum.Enum):
    """What to do with a file that exists."""

    ERROR = "error"
    SKIP = "skip"
    OVERWRITE = "overwrite"


@dataclass(frozen=True)
class PlannedFile:
    """A file as it will be written."""

    dest: Path
    """Absolute."""

    content: bytes


@dataclass(frozen=True)
class Plan:
    """The files of a build, rendered."""

    dest: Path
    files: tuple[PlannedFile, ...]


def find_conflicts(plan: Plan) -> tuple[Path, ...]:
    """The destinations of the plan that exist."""
    raise NotImplementedError


def apply_plan(plan: Plan, on_conflict: OnConflict = OnConflict.ERROR) -> None:
    """Write the files.

    `ERROR`: if anything exists, `ConflictError` with all the paths and
    nothing is written. `SKIP` keeps the existing files, `OVERWRITE`
    replaces them.
    """
    raise NotImplementedError


def make_plan(
    bootstrap: Bootstrap, dest: Path, given: Mapping[str, str]
) -> Plan:
    """Read, render and check everything; write nothing.

    `MissingParamsError` lists all the required params that were not given.
    A rendered path outside `dest` is `DestinationError`. The first
    failure of a template stops the plan, with its file and line.
    """
    raise NotImplementedError
