"""The programmatic API of `export`; the CLI is a thin layer over it."""

from __future__ import annotations

from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap, collect_files
from py_bootstrap.discovery import load
from py_bootstrap.errors import BootstrapError
from py_bootstrap.log import get_logger
from py_bootstrap.plan import OnConflict, Plan, PlannedFile, apply_plan


def export(
    reference: str | Path,
    dest: Path | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> tuple[Path, ...]:
    """Load a bootstrap and copy it as it is; see `export_bootstrap`."""
    return export_bootstrap(load(reference), dest, force=force, dry_run=dry_run)


def export_bootstrap(
    bootstrap: Bootstrap,
    dest: Path | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> tuple[Path, ...]:
    """Copy the directory of a loaded bootstrap to `dest`, to change it.

    The copy is the bootstrap itself, so that `dest` is a bootstrap as a
    path (`bootstrap build ./dest`): every file as it is, templates not
    rendered, the names (`dot-`, `@NAME@`) as written, the root
    `__init__.py` (the descriptor) included, the executable bit kept; the
    system files of an OS (`is_system_name`) and `__pycache__` are left
    out. It is the bootstrap alone: with `INCLUDES` the own `__init__.py` is
    copied as it is, and the `Params` of the domain are not added.

    `dest` is `./<name>`, where `name` is the part of the id after the last
    `/` (the directory name for a path). The result is the paths that were
    written, absolute, sorted by their `as_posix()` text as `build` sorts
    its dry run; with `dry_run` the ones that would be, and nothing is
    written.

    Errors are those of `build`: an existing file is `ConflictError` with
    all the paths and nothing is written, unless `force` replaces them; a
    `dest` that cannot be written (a file where a directory must be) and a
    symlink to a directory in the bootstrap are a plain `BootstrapError`
    with the path; a `dest` that is the directory of the bootstrap or lies
    inside it is a `BootstrapError` too, so a copy never lands in its own
    source (`cd kit && bootstrap export ./` would make `kit/kit`).
    """
    if dest is None:
        dest = Path(".") / bootstrap.id.rsplit("/", 1)[-1]
    dest = dest.resolve()
    root = bootstrap.root.resolve()
    if dest == root or root in dest.parents:
        raise BootstrapError(
            f"{bootstrap.id}: cannot export into itself: {dest}"
            " (give another --dest)"
        )
    files = []
    for path, file in collect_files(bootstrap, with_descriptor=True).items():
        executable = file.source.stat().st_mode & 0o111
        files.append(
            PlannedFile(
                dest.joinpath(*path.parts),
                file.source.read_bytes(),
                0o755 if executable else 0o644,
            )
        )
    files.sort(key=lambda file: file.dest.as_posix())
    plan = Plan(dest, tuple(files))
    get_logger().debug("export plan: %d files into %s", len(files), dest)
    if not dry_run:
        apply_plan(plan, OnConflict.OVERWRITE if force else OnConflict.ERROR)
    return tuple(file.dest for file in plan.files)
