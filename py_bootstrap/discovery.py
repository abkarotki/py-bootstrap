"""Domains and bootstraps, found without importing what is not the target.

A package adds a domain by an entry point of the group `py_bootstrap`: the
name of the entry point is the domain, the value is the package of the
domain (`ingots.py_bootstrap`). A subdirectory of it is a bootstrap if its
name matches `^[a-z]\\w*$` and it has an `__init__.py` with `DESCRIPTION`.
A domain `__all__` lists the bootstraps it offers; the others are hidden
but may be included.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.errors import (
    BootstrapError,
    BrokenBootstrapError,
    UnknownBootstrapError,
)
from py_bootstrap.params import Params

GROUP = "py_bootstrap"
NAME = re.compile(r"[a-z]\w*")
RESERVED = frozenset(
    {
        "dest",
        "force",
        "skip_existing",
        "dry_run",
        "verbosity",
        "help",
        "reference",
        "on_conflict",
    }
)


def split_id(bootstrap_id: str) -> tuple[str, str]:
    """`domain/name` into its two parts; else `UnknownBootstrapError`."""
    parts = bootstrap_id.split("/")
    if len(parts) != 2 or not all(parts):
        raise UnknownBootstrapError(
            f"{bootstrap_id!r} is not an id of the form domain/name",
            bootstrap_id,
        )
    return parts[0], parts[1]


def find_domains() -> tuple[str, ...]:
    """The names of the domains, sorted, from the metadata alone: no
    package is imported."""
    points = importlib.metadata.entry_points(group=GROUP)
    return tuple(sorted({point.name for point in points}))


def is_path(reference: str) -> bool:
    """A reference is a path if it begins with `./`, `../`, `/` or `~`;
    any other is an id. The file system is not looked at."""
    return reference.startswith(("./", "../", "/", "~"))


def load(reference: str | Path) -> Bootstrap:
    """Load one bootstrap with its includes and the params of its domain.

    An id (`domain/name`) is looked up in the installed domains; only the
    packages of this bootstrap and its includes are imported.
    A path (`is_path`, or a `Path`) is the bootstrap directory itself: the
    id of the result is its directory name, it has no domain and so no
    domain `Params`; its `INCLUDES` are ids or paths relative to it.
    `UnknownBootstrapError` if there is none, it is hidden, its directory
    has no `__init__.py` or the descriptor has no `DESCRIPTION`;
    `BrokenBootstrapError` if the descriptor raises on import, has no
    `Params` class or a param with a reserved name (`dest`, `force`,
    `skip_existing`, `dry_run`, `verbosity`, `help`, `reference`,
    `on_conflict`), or two packages claim the domain. A sibling of a broken
    bootstrap still loads.
    """
    if isinstance(reference, str) and not is_path(reference):
        return _load_by_id(reference)
    return _load_by_path(reference)


def _load_by_id(bootstrap_id: str) -> Bootstrap:
    domain, name = split_id(bootstrap_id)
    if not NAME.fullmatch(name):
        raise UnknownBootstrapError(
            f"{bootstrap_id!r} is not the id of a bootstrap", bootstrap_id
        )
    packages = sorted(
        {
            point.module
            for point in importlib.metadata.entry_points(group=GROUP)
            if point.name == domain
        }
    )
    if not packages:
        raise UnknownBootstrapError(
            f"no domain {domain!r} for {bootstrap_id!r}", bootstrap_id
        )
    if len(packages) > 1:
        raise BrokenBootstrapError(
            f"{bootstrap_id}: the domain {domain!r} is claimed by "
            + " and ".join(packages),
            bootstrap_id,
            "the domain is claimed by " + " and ".join(packages),
        )
    package = _import(packages[0], bootstrap_id)
    if not hasattr(package, "__path__"):
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {packages[0]} is a module, not a package",
            bootstrap_id,
            f"{packages[0]} is a module, not a package",
        )
    root = Path(next(iter(package.__path__))) / name
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"no bootstrap {bootstrap_id!r}", bootstrap_id
        )
    descriptor = _import(f"{packages[0]}.{name}", bootstrap_id)
    return _make(bootstrap_id, root, descriptor)


def _load_by_path(reference: str | Path) -> Bootstrap:
    root = Path(reference).expanduser().resolve()
    bootstrap_id = root.name
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"{str(reference)!r} is not a bootstrap: no {root / '__init__.py'}",
            bootstrap_id,
        )
    return _make(bootstrap_id, root, _import_path(root, bootstrap_id))


def _import(module: str, bootstrap_id: str) -> ModuleType:
    try:
        return importlib.import_module(module)
    except Exception as error:
        raise _broken(bootstrap_id, module, error) from error


def _import_path(root: Path, bootstrap_id: str) -> ModuleType:
    digest = hashlib.sha1(str(root).encode()).hexdigest()[:12]
    module = f"_py_bootstrap_path_{digest}"
    init = root / "__init__.py"
    spec = importlib.util.spec_from_file_location(
        module, init, submodule_search_locations=[str(root)]
    )
    assert spec is not None and spec.loader is not None
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[module] = loaded
    try:
        spec.loader.exec_module(loaded)
    except Exception as error:
        del sys.modules[module]
        raise _broken(bootstrap_id, str(init), error) from error
    return loaded


def _broken(bootstrap_id: str, what: str, error: Exception) -> BootstrapError:
    reason = f"{type(error).__name__}: {error}"
    return BrokenBootstrapError(
        f"{bootstrap_id}: cannot import {what}: {reason}", bootstrap_id, reason
    )


def _make(bootstrap_id: str, root: Path, descriptor: ModuleType) -> Bootstrap:
    description = getattr(descriptor, "DESCRIPTION", None)
    if description is not None and not isinstance(description, str):
        reason = f"DESCRIPTION must be a str, not {type(description).__name__}"
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {reason}", bootstrap_id, reason
        )
    if description is None:
        raise UnknownBootstrapError(
            f"{bootstrap_id!r} is not a bootstrap: its descriptor has no "
            "DESCRIPTION",
            bootstrap_id,
        )
    params = getattr(descriptor, "Params", None)
    if not (isinstance(params, type) and issubclass(params, Params)):
        raise BrokenBootstrapError(
            f"{bootstrap_id}: the descriptor has no Params class",
            bootstrap_id,
            "no Params class",
        )
    reserved = sorted(RESERVED & set(params.declared()))
    if reserved:
        reason = "reserved names of params: " + ", ".join(reserved)
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {reason}", bootstrap_id, reason
        )
    return Bootstrap(
        id=bootstrap_id, root=root, description=description, params=params
    )
