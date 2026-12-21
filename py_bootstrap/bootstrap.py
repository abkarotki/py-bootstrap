"""The model of a bootstrap, read from its directory: data, and the
functions that read it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from py_bootstrap.errors import BootstrapError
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
    it into `compose_params`. Slice 5."""

    includes: tuple[Bootstrap, ...] = ()
    """`INCLUDES`, resolved, in order. Slice 5: slice 1 builds with none."""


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
    """The class the templates are rendered with: the own `params` first,
    then those of the includes in order, then the domain class.

    A class that another in the list already inherits is dropped, so the
    bases stay consistent; a conflict that remains is `BrokenBootstrapError`.

    Slice 1: no includes and no domain class, so it is the own `params`.
    """
    return bootstrap.params


def collect_files(
    bootstrap: Bootstrap, *, with_descriptor: bool = False
) -> dict[PurePosixPath, SourceFile]:
    """All files by path; the `__init__.py` at the root of a bootstrap, any
    `__pycache__` and any part that `is_system_name` are left out (a nested
    `pkg/__init__.py` is a file). With `with_descriptor` the root
    `__init__.py` is kept: that is what `export` copies.

    A file of the bootstrap wins over an included one; two includes with
    one path and no file of its own there: `IncludeError`.

    Slice 1 has no includes: the files of the bootstrap alone.
    """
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
