"""Domains and bootstraps; only `list_bootstraps` imports more than the target.

A package adds a domain by an entry point of the group `py_bootstrap`: the
name of the entry point is the domain, the value is the package of the
domain (`ingots.py_bootstrap`). A subdirectory of it is a bootstrap if its
name matches `^[a-z]\\w*$` and it has an `__init__.py` with `DESCRIPTION`.
The `__init__.py` of the domain may hold a `Params` class, mixed into every
bootstrap of the domain, and `__all__`, the bootstraps it offers; the others
are hidden but may be included. A bad `Params` or `__all__` breaks every
bootstrap of the domain.

`load` imports the package of the domain and of that one bootstrap (and
its includes); `list_bootstraps` imports every domain and every candidate.
What a plugin does while it is imported (an `Exception`, a `SystemExit`)
breaks that bootstrap alone; a `KeyboardInterrupt` is not caught.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.metadata
import importlib.util
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from types import ModuleType

from py_bootstrap.bootstrap import Bootstrap, collect_files, compose_params
from py_bootstrap.errors import (
    BootstrapError,
    BrokenBootstrapError,
    IncludeError,
    UnknownBootstrapError,
)
from py_bootstrap.log import get_logger
from py_bootstrap.params import Params

GROUP = "py_bootstrap"
NAME = re.compile(r"[a-z]\w*")
_WORD_BREAK = re.compile(r"(?<=[^\W_])_(?=[^\W_])")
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


def canonical_id(bootstrap_id: str) -> str:
    """The id of `domain/name` as it is shown: the name has hyphens where
    the package has underscores (`ingots/op-policy` for `op_policy`).
    Both spellings are read; anything that is not `domain/name` (a path,
    a text of another form) is returned as it is."""
    parts = bootstrap_id.split("/")
    if is_path(bootstrap_id) or len(parts) != 2 or not all(parts):
        return bootstrap_id
    return f"{parts[0]}/{_kebab(parts[1])}"


def _kebab(name: str) -> str:
    """An underscore between two letters or digits is a hyphen; a leading,
    a trailing and a doubled one stay."""
    return _WORD_BREAK.sub("-", name)


def _package_name(name: str) -> str:
    return name.replace("-", "_")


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
    whose name is not valid (`python-library`, `Upper`) but whose
    `__init__.py` declares a `DESCRIPTION` is listed as broken, with the
    rule of the name (the source is parsed, not imported); one
    that fails to load (`BrokenBootstrapError`, also a raise on import) is
    listed with its reason, a failing include (`IncludeError`) too, and so
    is a bootstrap whose params cannot be combined or whose files clash
    (`compose_params`, `collect_files`; so is a symlink to a directory,
    a plain `BootstrapError`, and any exception of a foreign `Params` while
    the classes are combined). With
    an `__all__` in the domain only its names are listed, one that is no
    bootstrap as broken; a bad `Params` or `__all__` of the domain breaks
    each of its bootstraps.
    A domain that cannot be imported, is not a package or a directory, or
    is claimed by two packages is listed once, by its bare name, with its
    reason. Every `BootstrapError` and every exception a plugin raises is
    a reason, never an exception of `list_bootstraps`; no domain gives an empty tuple.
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
        found.extend(_list_domain(_read_domain(domain, path, name)))
    return tuple(sorted(found, key=lambda item: item.id))


@dataclass(frozen=True)
class _Domain:
    """What the package of a domain says about its bootstraps."""

    name: str
    root: Path
    package: str
    params: type[Params] | None
    """The `Params` class of the package, if any."""

    offered: frozenset[str] | None
    """`__all__`; `None` offers every bootstrap."""

    broken: str | None = None
    """Why the package is bad (its `Params` or `__all__`): every bootstrap
    of the domain is broken with it."""


@dataclass(frozen=True)
class _Place:
    """Where a bootstrap is, before it is imported."""

    id: str
    root: Path
    module: str | None
    """The dotted name to import; `None` for a bootstrap by a path."""

    domain: _Domain | None


def _is_misnamed_bootstrap(directory: Path) -> bool:
    """A directory that declares a `DESCRIPTION` in its `__init__.py` but
    whose name cannot be an id (`python-library`). The source is parsed,
    never imported: a name with a hyphen cannot be imported at all. A
    private name, a file that does not parse and a directory without
    `DESCRIPTION` are no bootstrap."""
    name = directory.name
    if NAME.fullmatch(name) or name.startswith(("_", ".")):
        return False
    try:
        tree = ast.parse((directory / "__init__.py").read_text("utf-8"))
    except (OSError, SyntaxError, ValueError):
        return False
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        if any(
            isinstance(t, ast.Name) and t.id == "DESCRIPTION" for t in targets
        ):
            return True
    return False


def _list_domain(domain: _Domain) -> list[Listed]:
    try:
        directories = sorted(domain.root.iterdir())
    except OSError as error:
        reason = f"cannot read {domain.root}: {error.strerror}"
        return [Listed(domain.name, "", reason)]
    names = [
        directory.name
        for directory in directories
        if NAME.fullmatch(directory.name)
    ]
    found = []
    if domain.offered is None:
        for directory in directories:
            if _is_misnamed_bootstrap(directory):
                reason = (
                    f"the name {directory.name!r} is not valid: "
                    "a lowercase letter, then letters, digits or "
                    "underscores"
                )
                found.append(
                    Listed(f"{domain.name}/{directory.name}", "", reason)
                )
    else:
        names = sorted(set(domain.offered))
    for name in names:
        bootstrap_id = f"{domain.name}/{_kebab(name)}"
        try:
            if not NAME.fullmatch(name):
                raise UnknownBootstrapError(f"no bootstrap {name!r}", name)
            bootstrap = _load_place(_find_id_place(domain, name))
            compose_params(bootstrap)
            collect_files(bootstrap)
        except UnknownBootstrapError:
            if domain.offered is not None:
                reason = f"{name!r} is in __all__ but is no bootstrap"
                found.append(Listed(bootstrap_id, "", reason))
        except BrokenBootstrapError as error:
            found.append(Listed(bootstrap_id, "", error.reason))
        except BootstrapError as error:
            found.append(Listed(bootstrap_id, "", str(error)))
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
    domain `Params`; its `INCLUDES` are ids or paths relative to it (a
    bootstrap of a domain names ids only). The includes are loaded with it,
    in order, into `Bootstrap.includes`.
    `UnknownBootstrapError` if there is none, it is not offered by `__all__`
    of its domain, its directory
    has no `__init__.py` or the descriptor has no `DESCRIPTION`;
    `BrokenBootstrapError` if the descriptor raises on import (an
    `Exception` or a `SystemExit`, as `SystemExit: 3`; a
    `KeyboardInterrupt` is not caught), the domain package is no directory
    (it is in a zip archive on `sys.path`: bootstraps are read as files),
    the descriptor has no `Params` class or a param with a reserved name
    (`dest`, `force`, `skip_existing`, `dry_run`, `verbosity`, `help`,
    `reference`, `on_conflict`), `INCLUDES` is no list or tuple of `str`, or
    the `Params` or `__all__` of the domain are bad, or two packages claim
    the domain; an include that is broken is `BrokenBootstrapError` with its
    own id and the chain in the message. `IncludeError` for an include that
    is unknown or is no bootstrap, a cycle (found by the resolved directory)
    and an include inside, or containing, a bootstrap of the chain above it;
    a bootstrap reached along two ways is opened once, so its descriptor
    runs once and the ways share one `Params` class. The message holds
    the chain of ids, `a -> b -> a`. A sibling of a broken bootstrap still
    loads.
    """
    if isinstance(reference, str) and not is_path(reference):
        return _load_place(_locate_id(reference, offered_only=True))
    return _load_place(_locate_path(reference))


def _locate_id(bootstrap_id: str, *, offered_only: bool) -> _Place:
    """Where `domain/name` is. A target must be offered by its domain
    (`__all__`); an include need not be."""
    domain_name, name = split_id(bootstrap_id)
    name = _package_name(name)
    if not NAME.fullmatch(name):
        raise UnknownBootstrapError(
            f"{bootstrap_id!r} is not the id of a bootstrap", bootstrap_id
        )
    path, package = _import_domain(domain_name, bootstrap_id)
    domain = _read_domain(domain_name, path, package)
    if offered_only and domain.offered is not None:
        if name not in domain.offered:
            raise UnknownBootstrapError(
                f"{bootstrap_id!r} is not offered by the domain "
                f"{domain_name!r}",
                bootstrap_id,
            )
    return _find_id_place(domain, name)


def _find_id_place(domain: _Domain, name: str) -> _Place:
    bootstrap_id = f"{domain.name}/{_kebab(name)}"
    root = domain.root / name
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"no bootstrap {bootstrap_id!r}", bootstrap_id
        )
    return _Place(bootstrap_id, root, f"{domain.package}.{name}", domain)


def _locate_path(reference: str | Path) -> _Place:
    root = Path(reference).expanduser().resolve()
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"{str(reference)!r} is not a bootstrap: no {root / '__init__.py'}",
            root.name,
        )
    return _Place(root.name, root, None, None)


_Opened = dict[tuple[str, Path], tuple[Bootstrap, list[str]]]
"""The bootstraps opened by one load, by id and resolved directory: a
descriptor is imported once however many ways lead to it, so the ways share
one `Params` class."""


def _load_place(place: _Place) -> Bootstrap:
    """The bootstrap and its includes, recursively."""
    opened: _Opened = {}
    real = place.root.resolve()
    bootstrap, refs = _open_once(place, real, opened)
    return _load_includes(place, bootstrap, refs, ((place.id, real),), opened)


def _open_once(
    place: _Place, real: Path, opened: _Opened
) -> tuple[Bootstrap, list[str]]:
    key = (place.id, real)
    if key not in opened:
        opened[key] = _open(place)
    return opened[key]


def _load_includes(
    place: _Place,
    bootstrap: Bootstrap,
    refs: list[str],
    stack: tuple[tuple[str, Path], ...],
    opened: _Opened,
) -> Bootstrap:
    """Fill `includes`; `stack` is the chain of the bootstraps being loaded,
    each with its resolved directory, the includer last."""
    includes = []
    for ref in refs:
        if place.domain is not None and is_path(ref):
            chain = " -> ".join(bootstrap_id for bootstrap_id, _ in stack)
            reason = (
                f"INCLUDES names the path {ref!r}: a bootstrap of a domain "
                "names ids only"
            )
            message = f"{chain}: {reason}"
            raise BrokenBootstrapError(
                message, place.id, reason if len(stack) == 1 else message
            )
        includes.append(_load_include(ref, place, stack, opened))
    return replace(bootstrap, includes=tuple(includes))


def _load_include(
    ref: str,
    includer: _Place,
    stack: tuple[tuple[str, Path], ...],
    opened: _Opened,
) -> Bootstrap:
    ids = [bootstrap_id for bootstrap_id, _ in stack]
    path = None
    if is_path(ref):
        path = _resolve_include_path(includer.root, ref)
        include_id = path.name
    else:
        include_id = ref
    chain = " -> ".join([*ids, include_id])
    with _wrap_with_chain(chain):
        place = (
            _locate_include_path(path, ref)
            if path is not None
            else _locate_id(ref, offered_only=False)
        )
    real = place.root.resolve()
    if any(real == other for _, other in stack):
        raise IncludeError(f"{chain}: a cycle of INCLUDES", None)
    for other_id, other in stack:
        if other in real.parents:
            raise IncludeError(
                f"{chain}: {include_id} lies inside {other_id}, its files "
                "would be built twice",
                None,
            )
        if real in other.parents:
            raise IncludeError(
                f"{chain}: {include_id} contains {other_id}, which would be "
                "built as a file of it",
                None,
            )
    with _wrap_with_chain(chain):
        bootstrap, refs = _open_once(place, real, opened)
    return _load_includes(
        place, bootstrap, refs, (*stack, (place.id, real)), opened
    )


def _resolve_include_path(includer_root: Path, ref: str) -> Path:
    """The directory a path include names: relative to the includer."""
    return (includer_root / Path(ref).expanduser()).resolve()


def _locate_include_path(root: Path, ref: str) -> _Place:
    if not (root / "__init__.py").is_file():
        raise UnknownBootstrapError(
            f"{ref!r} is not a bootstrap: no {root / '__init__.py'}", root.name
        )
    return _Place(root.name, root, None, None)


@contextmanager
def _wrap_with_chain(chain: str) -> Iterator[None]:
    """What fails while an include is located or imported is told with the
    chain of ids that led to it (`a -> b`)."""
    try:
        yield
    except UnknownBootstrapError as error:
        raise IncludeError(f"{chain}: {error}", None) from error
    except BrokenBootstrapError as error:
        reason = f"{chain}: {error.reason}"
        raise BrokenBootstrapError(reason, error.id, reason) from error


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


def _read_domain(domain: str, root: Path, package: str) -> _Domain:
    """The `Params` and the `__all__` of the package of a domain. A bad one
    is not raised here: it is `broken`, and breaks each bootstrap of the
    domain that is opened."""
    module = sys.modules[package]
    params = getattr(module, "Params", None)
    if params is not None:
        if not (isinstance(params, type) and issubclass(params, Params)):
            reason = f"the Params of {package} is no Params class"
            return _Domain(domain, root, package, None, None, reason)
        reserved = _find_reserved(params, package)
        if reserved:
            return _Domain(domain, root, package, None, None, reserved)
    offered = None
    if hasattr(module, "__all__"):
        names = module.__all__
        if not isinstance(names, (list, tuple)) or not all(
            isinstance(name, str) for name in names
        ):
            reason = f"__all__ of {package} must be a list or tuple of str"
            return _Domain(domain, root, package, params, None, reason)
        offered = frozenset(_package_name(name) for name in names)
    return _Domain(domain, root, package, params, offered)


def _make_broken(bootstrap_id: str, reason: str) -> BrokenBootstrapError:
    return BrokenBootstrapError(
        f"{bootstrap_id}: {reason}", bootstrap_id, reason
    )


def _find_reserved(params: type[Params], place: str) -> str | None:
    """The reason if `params` declares a reserved name."""
    reserved = sorted(RESERVED & set(params.declared()))
    if reserved:
        return (
            "reserved names of params: " + ", ".join(reserved) + f" in {place}"
        )
    return None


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


def _open(place: _Place) -> tuple[Bootstrap, list[str]]:
    """Import the descriptor and check it: the bootstrap without its
    includes, and the references of `INCLUDES` still to be loaded."""
    if place.module is None:
        init = str(place.root / "__init__.py")
        descriptor = _import_path(place.root, place.id)
        where = init
    else:
        descriptor = _import(place.module, place.id)
        where = place.module
    description = getattr(descriptor, "DESCRIPTION", None)
    if description is not None and not isinstance(description, str):
        raise _make_broken(
            place.id,
            f"DESCRIPTION must be a str, not {type(description).__name__} "
            f"in {where}",
        )
    if description is None:
        raise UnknownBootstrapError(
            f"{place.id!r} is not a bootstrap: its descriptor has no "
            "DESCRIPTION",
            place.id,
        )
    next_steps = getattr(descriptor, "NEXT_STEPS", "")
    if not isinstance(next_steps, str):
        raise _make_broken(
            place.id,
            f"NEXT_STEPS must be a str, not {type(next_steps).__name__} "
            f"in {where}",
        )
    exclude = getattr(descriptor, "EXCLUDE", ())
    if not isinstance(exclude, (list, tuple)) or not all(
        isinstance(pattern, str) for pattern in exclude
    ):
        raise _make_broken(
            place.id, f"EXCLUDE must be a list or tuple of str in {where}"
        )
    for pattern in exclude:
        if (
            not pattern
            or pattern.startswith(("/", "~"))
            or ".." in PurePosixPath(pattern).parts
        ):
            raise _make_broken(
                place.id,
                f"EXCLUDE pattern {pattern!r} must be a relative path or "
                f"glob in {where}",
            )
    params = getattr(descriptor, "Params", None)
    if not (isinstance(params, type) and issubclass(params, Params)):
        raise _make_broken(place.id, f"no Params class in {where}")
    reserved = _find_reserved(params, where)
    if reserved:
        raise _make_broken(place.id, reserved)
    if place.domain is not None and place.domain.broken:
        raise _make_broken(place.id, place.domain.broken)
    refs = getattr(descriptor, "INCLUDES", ())
    if not isinstance(refs, (list, tuple)) or not all(
        isinstance(ref, str) for ref in refs
    ):
        raise _make_broken(
            place.id, f"INCLUDES must be a list or tuple of str in {where}"
        )
    bootstrap = Bootstrap(
        id=place.id,
        root=place.root,
        description=description,
        params=params,
        domain_params=place.domain.params if place.domain else None,
        next_steps=next_steps,
        exclude=tuple(exclude),
    )
    return bootstrap, list(refs)
