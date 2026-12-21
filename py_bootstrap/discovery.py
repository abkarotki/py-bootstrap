"""Domains and bootstraps; only `list_bootstraps` imports more than the target.

A package adds a domain by an entry point of the group `py_bootstrap`: the
name of the entry point is the domain, the value is the package of the
domain (`ingots.py_bootstrap`). A subdirectory of it is a bootstrap if its
name matches `^[a-z]\\w*$` and it has an `__init__.py` with `DESCRIPTION`.
A domain `__all__` lists the bootstraps it offers; the others are hidden
but may be included.

`load` imports the package of the domain and of that one bootstrap (and
its includes); `list_bootstraps` imports every domain and every candidate.
What a plugin does while it is imported (an `Exception`, a `SystemExit`)
breaks that bootstrap alone; a `KeyboardInterrupt` is not caught.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.errors import BrokenBootstrapError, UnknownBootstrapError
from py_bootstrap.log import get_logger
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


@dataclass(frozen=True)
class Listed:
    """One line of `list`: a bootstrap, or a domain that failed whole."""

    id: str
    """`domain/name`; the bare domain name if the domain itself failed."""

    description: str
    """`DESCRIPTION`; empty if it failed."""

    reason: str | None
    """Why it cannot be loaded; `None` for a good one."""


def list_bootstraps() -> tuple[Listed, ...]:
    """Every bootstrap of every installed domain, sorted by id.

    This imports each domain and each candidate, unlike every other
    function here. What a plugin raises while it is imported, an
    `Exception` or a `SystemExit` (a `sys.exit()` at import time), makes
    that bootstrap or domain broken; a `KeyboardInterrupt` goes through.
    Every reason names its place: `no Params class in ingots.old`,
    `cannot import ingots.old: RuntimeError: boom`; a domain that is no
    directory (a package in a zip archive on `sys.path`) is one entry by
    its bare name, `the domain package is not a directory: <path>`.

    A candidate is a subdirectory of the domain package with
    an `__init__.py` whose name matches `^[a-z]\\w*$`; one that is no
    bootstrap (`UnknownBootstrapError`: no `DESCRIPTION`) is left out, one
    that fails to load (`BrokenBootstrapError`, also a raise on import) is
    listed with its reason.
    A domain that cannot be imported, is not a package or a directory, or
    is claimed by two packages is listed once, by its bare name, with its
    reason. Never raises for a plugin; no domain gives an empty tuple.
    """
    found: list[Listed] = []
    for domain in find_domains():
        try:
            path, name = _import_domain(domain, domain)
        except BrokenBootstrapError as error:
            get_logger().info("domain %s: failed", domain)
            found.append(Listed(domain, "", error.reason))
            continue
        get_logger().info("domain %s: imported %s", domain, name)
        found.extend(_list_domain(domain, path, name))
    return tuple(sorted(found, key=lambda item: item.id))


def _list_domain(domain: str, root: Path, package_name: str) -> list[Listed]:
    found = []
    try:
        directories = sorted(root.iterdir())
    except OSError as error:
        reason = f"cannot read {root}: {error.strerror}"
        return [Listed(domain, "", reason)]
    for directory in directories:
        name = directory.name
        if not NAME.fullmatch(name):
            continue
        bootstrap_id = f"{domain}/{name}"
        try:
            bootstrap = _load_in(bootstrap_id, package_name, root, name)
        except UnknownBootstrapError:
            continue
        except BrokenBootstrapError as error:
            found.append(Listed(bootstrap_id, "", error.reason))
        else:
            found.append(Listed(bootstrap_id, bootstrap.description, None))
    return found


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
    `BrokenBootstrapError` if the descriptor raises on import (an
    `Exception` or a `SystemExit`, as `SystemExit: 3`; a
    `KeyboardInterrupt` is not caught), the domain package is no directory
    (it is in a zip archive on `sys.path`: bootstraps are read as files),
    the descriptor has no `Params` class or a param with a reserved name
    (`dest`, `force`, `skip_existing`, `dry_run`, `verbosity`, `help`,
    `reference`, `on_conflict`), or two packages claim the domain. A sibling of a broken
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
    root, package_name = _import_domain(domain, bootstrap_id)
    return _load_in(bootstrap_id, package_name, root, name)


def _load_in(
    bootstrap_id: str, package_name: str, package_root: Path, name: str
) -> Bootstrap:
    root = package_root / name
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"no bootstrap {bootstrap_id!r}", bootstrap_id
        )
    module = f"{package_name}.{name}"
    return _make(bootstrap_id, root, _import(module, bootstrap_id), module)


def _import_domain(domain: str, bootstrap_id: str) -> tuple[Path, str]:
    """The directory of a domain package and its name; `UnknownBootstrapError` if
    there is no such domain, `BrokenBootstrapError` if it is claimed by two
    packages, cannot be imported, is a module or is no directory."""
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
    path = next(iter(package.__path__), None)
    if path is None or not Path(path).is_dir():
        reason = f"the domain package is not a directory: {path or packages[0]}"
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {reason}", bootstrap_id, reason
        )
    return Path(path), packages[0]


def _load_by_path(reference: str | Path) -> Bootstrap:
    root = Path(reference).expanduser().resolve()
    bootstrap_id = root.name
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"{str(reference)!r} is not a bootstrap: no {root / '__init__.py'}",
            bootstrap_id,
        )
    init = str(root / "__init__.py")
    return _make(bootstrap_id, root, _import_path(root, bootstrap_id), init)


@contextmanager
def _without_bytecode() -> Iterator[None]:
    """Importing a descriptor must leave no `__pycache__` beside it."""
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        yield
    finally:
        sys.dont_write_bytecode = keep


def _import(module: str, bootstrap_id: str) -> ModuleType:
    try:
        with _without_bytecode():
            return importlib.import_module(module)
    except (Exception, SystemExit) as error:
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
        with _without_bytecode():
            spec.loader.exec_module(loaded)
    except (Exception, SystemExit) as error:
        del sys.modules[module]
        raise _broken(bootstrap_id, str(init), error) from error
    return loaded


def _broken(
    bootstrap_id: str, place: str, error: Exception | SystemExit
) -> BrokenBootstrapError:
    """What a plugin raised while it was imported, as a broken bootstrap.

    The reason is `cannot import <place>: <Type>[: <message>]`: the text of
    `SystemExit(3)` is `SystemExit: 3`, that of `sys.exit()` plain
    `SystemExit`. `KeyboardInterrupt` is never passed here.
    """
    text = (
        f"{type(error).__name__}: {error}"
        if str(error)
        else (type(error).__name__)
    )
    reason = f"cannot import {place}: {text}"
    return BrokenBootstrapError(
        f"{bootstrap_id}: {reason}", bootstrap_id, reason
    )


def _make(
    bootstrap_id: str, root: Path, descriptor: ModuleType, place: str
) -> Bootstrap:
    description = getattr(descriptor, "DESCRIPTION", None)
    if description is not None and not isinstance(description, str):
        reason = (
            f"DESCRIPTION must be a str, not {type(description).__name__} "
            f"in {place}"
        )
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
        reason = f"no Params class in {place}"
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {reason}", bootstrap_id, reason
        )
    reserved = sorted(RESERVED & set(params.declared()))
    if reserved:
        reason = (
            "reserved names of params: " + ", ".join(reserved) + f" in {place}"
        )
        raise BrokenBootstrapError(
            f"{bootstrap_id}: {reason}", bootstrap_id, reason
        )
    return Bootstrap(
        id=bootstrap_id, root=root, description=description, params=params
    )
