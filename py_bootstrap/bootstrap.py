"""The model of a bootstrap, read from its directory: data, and the
functions that read it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from py_bootstrap.errors import (
    BootstrapError,
    BrokenBootstrapError,
    IncludeError,
)
from py_bootstrap.params import Params
from py_bootstrap.render import SUFFIX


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

    params: type[Params] = Params
    """The `Params` class of the descriptor: its own class body, so that
    `diagnose` knows what the bootstrap declares itself."""

    domain_params: type[Params] | None = None
    """The `Params` class of the domain package, if any; the loader mixes
    it into `compose_params`; `None` for a bootstrap by a path."""

    includes: tuple[Bootstrap, ...] = ()
    """`INCLUDES`, loaded, in order. A bootstrap of a domain names ids
    only (`domain/name`); one by a path may name a path relative to its
    directory too. The loader fills this and rejects a cycle."""

    next_steps: str = ""
    """`NEXT_STEPS` of the descriptor, as written (with `@NAME@`
    placeholders); empty when the descriptor has none."""

    exclude: tuple[str, ...] = ()
    """`EXCLUDE` of the descriptor: the paths and globs of the files of
    this bootstrap that a build does not take (see `collect_files`)."""


SYSTEM_NAMES = frozenset(
    {
        # macOS
        ".ds_store",
        ".appledouble",
        ".lsoverride",
        ".spotlight-v100",
        ".trashes",
        ".fseventsd",
        ".temporaryitems",
        ".documentrevisions-v100",
        "__macosx",
        # Windows
        "thumbs.db",
        "ehthumbs.db",
        "desktop.ini",
        "$recycle.bin",
        "system volume information",
        # Linux desktops
        ".directory",
    }
)
"""Names of the files and directories that an OS or its file manager makes
(`.DS_Store`, `Thumbs.db`), casefolded: Windows and macOS do not tell
`Thumbs.db` from `thumbs.db`. They are never part of a bootstrap."""


def is_system_name(name: str) -> bool:
    """Whether one path part is a system file of an OS: its casefolded name
    is in `SYSTEM_NAMES`, or begins with `._` (the AppleDouble file of a
    file) or with `.trash-` (the `.Trash-1000` of a Linux volume; the
    prefix is casefolded too). `.git`, `.idea`
    and the like are not system names: they belong to the tools, not to an
    OS."""
    folded = name.casefold()
    return (
        folded in SYSTEM_NAMES
        or folded.startswith("._")
        or folded.startswith(".trash-")
    )


def is_template(path: PurePosixPath) -> bool:
    """Only `*.tmpl` is rendered; the rest is copied as bytes."""
    return path.name.endswith(SUFFIX)


def compose_params(bootstrap: Bootstrap) -> type[Params]:
    """The class the templates are rendered with, recursively: the own
    `params` first, then `compose_params(include)` of each include in
    order, then the domain class (so the domain class of an include comes
    along with it, inside the include's class, and what the include
    overrides stays overridden).

    A class that another in the list already inherits is dropped, so the
    bases stay consistent. A conflict of the bases that remains (a
    `TypeError`) is `BrokenBootstrapError` naming the includer, the
    includes whose classes are in the conflict and the domain of the
    includer if its class is; the ones that take no part are not named. Any
    other exception raised while the combined class is made (a foreign
    `__init_subclass__` or metaclass) is `BrokenBootstrapError` of the
    includer with its text. With no includes and no domain class it is the
    own `params`.
    """
    named = [(bootstrap.id, bootstrap.params)]
    named += [
        (include.id, compose_params(include)) for include in bootstrap.includes
    ]
    if bootstrap.domain_params is not None:
        domain = bootstrap.id.partition("/")[0]
        named.append((f"the domain {domain}", bootstrap.domain_params))
    bases: list[tuple[str, type[Params]]] = []
    for name, cls in named:
        inherited = any(
            other is not cls and issubclass(other, cls) for _, other in named
        )
        if not inherited and all(cls is not kept for _, kept in bases):
            bases.append((name, cls))
    try:
        return _combine_params(bases)
    except Exception as error:
        names = [bootstrap.id]
        if isinstance(error, TypeError):
            # the domain class of the includer is named as the domain even
            # when an include already carries it
            candidates = bases + [
                item
                for item in named[-1:]
                if item[0].startswith("the domain ")
                and all(item[1] is not cls for _, cls in bases)
            ]
            names += [name for name, _ in _find_conflict(candidates)]
        reason = (
            f"the Params of {', '.join(dict.fromkeys(names))} cannot be "
            f"combined: {error}"
        )
        raise BrokenBootstrapError(
            f"{bootstrap.id}: {reason}", bootstrap.id, reason
        ) from error


def _find_conflict(
    bases: list[tuple[str, type[Params]]],
) -> list[tuple[str, type[Params]]]:
    """The smallest part of `bases` that still cannot be combined."""
    conflict = list(bases)
    for item in bases:
        rest = [base for base in conflict if base is not item]
        try:
            _combine_params(rest)
        except TypeError:
            conflict = rest
    return conflict


def _combine_params(
    bases: list[tuple[str, type[Params]]],
) -> type[Params]:
    if len(bases) == 1:
        return bases[0][1]
    return type("ComposedParams", tuple(cls for _, cls in bases), {})


def collect_files(
    bootstrap: Bootstrap, *, with_descriptor: bool = False
) -> dict[PurePosixPath, SourceFile]:
    """All files by path, sorted; the `__init__.py` at the root of a
    bootstrap, any `__pycache__` and any part that `is_system_name` are left
    out (a nested `pkg/__init__.py` is a file). With `with_descriptor` the
    root `__init__.py` is kept: that is what `export` copies.

    The files of the includes come in the order of `INCLUDES`, recursively.
    A file of the bootstrap wins over an included one; two includes with
    one path and no file of its own there: `IncludeError` naming the owners
    of the two files and the path (`args[1]`), unless both are the same
    `source` (a diamond). `owner` of a file is the id of the bootstrap it
    comes from.

    A file that `bootstrap.exclude` names is left out: a pattern is an
    exact path or a glob (`*` is a part of a name, `**` any number of
    directories), anchored at the root of the bootstrap and matched against
    the path as the bootstrap holds it (`README.md.tmpl`, `dot-x`), and it
    takes a directory with everything under it (`docs` and `docs/**` are
    the same). Only the files of the bootstrap itself: an include has its
    own list. `with_descriptor` walks the bootstrap alone, never its
    includes, and leaves nothing out (`export` copies the bootstrap as it
    is).
    """
    own = _walk_own_files(bootstrap, with_descriptor)
    if with_descriptor:
        return own
    own = {
        path: file
        for path, file in own.items()
        if not _is_excluded(path, bootstrap.exclude)
    }
    files: dict[PurePosixPath, SourceFile] = {}
    for include in bootstrap.includes:
        for path, file in collect_files(include).items():
            if path in own:
                continue
            held = files.setdefault(path, file)
            if held.source != file.source:
                raise IncludeError(
                    f"{bootstrap.id}: {path} comes from both {held.owner}"
                    f" and {file.owner}; give {bootstrap.id} a file {path}"
                    " to settle it",
                    path,
                )
    files.update(own)
    return dict(sorted(files.items()))


def unmatched_excludes(bootstrap: Bootstrap) -> tuple[str, ...]:
    """The patterns of `bootstrap.exclude` that match no file of the
    bootstrap itself (a typo, a file that is gone), in their order. The
    descriptor is not a file of the bootstrap here."""
    paths = list(_walk_own_files(bootstrap, False))
    return tuple(
        pattern
        for pattern in bootstrap.exclude
        if not any(_is_excluded(path, (pattern,)) for path in paths)
    )


def _is_excluded(path: PurePosixPath, patterns: tuple[str, ...]) -> bool:
    """`path`, or a directory above it, matches a pattern."""
    names = [path, *(p for p in path.parents if p != PurePosixPath("."))]
    return any(
        name.full_match(pattern) for name in names for pattern in patterns
    )


def collect_next_steps(bootstrap: Bootstrap) -> list[tuple[str, str]]:
    """The `NEXT_STEPS` of the bootstrap and of its includes as pairs of
    an id and a stripped text, as written (not rendered): the bootstrap
    first, then its includes in the order of `INCLUDES`, depth first. An
    empty text is left out; a bootstrap reached twice (a diamond, found
    by its directory) is told once.
    """
    steps: list[tuple[str, str]] = []
    seen: set[Path] = set()

    def walk(current: Bootstrap) -> None:
        root = current.root.resolve()
        if root in seen:
            return
        seen.add(root)
        text = current.next_steps.strip()
        if text:
            steps.append((current.id, text))
        for include in current.includes:
            walk(include)

    walk(bootstrap)
    return steps


def _walk_own_files(
    bootstrap: Bootstrap, with_descriptor: bool
) -> dict[PurePosixPath, SourceFile]:
    files: dict[PurePosixPath, SourceFile] = {}
    for source in sorted(bootstrap.root.rglob("*")):
        path = PurePosixPath(source.relative_to(bootstrap.root).as_posix())
        if "__pycache__" in path.parts or any(
            is_system_name(part) for part in path.parts
        ):
            continue
        if source.is_symlink() and not source.is_file():
            raise BootstrapError(
                f"{bootstrap.id}: {path}: a symlink to a directory or a"
                " broken one (copy the files, or link a file)"
            )
        if not source.is_file():
            continue
        if path == PurePosixPath("__init__.py") and not with_descriptor:
            continue
        files[path] = SourceFile(path, source, bootstrap.id)
    return files
