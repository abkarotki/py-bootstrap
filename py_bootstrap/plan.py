"""From a bootstrap and the params to the files; nothing is written before
the whole plan is known and checked."""

from __future__ import annotations

import enum
import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from py_bootstrap.bootstrap import (
    Bootstrap,
    SourceFile,
    collect_files,
    collect_next_steps,
    compose_params,
    is_template,
)
from py_bootstrap.errors import (
    BootstrapError,
    ConflictError,
    DestinationError,
    MissingParamsError,
    UnknownParamError,
)
from py_bootstrap.log import get_logger
from py_bootstrap.params import Param, Params, computed
from py_bootstrap.render import render, render_parts, resolve_parts, scan


@dataclass(frozen=True)
class Described:
    """What a bootstrap asks for; the data of `describe`."""

    required: tuple[Param, ...]
    """No default and no derivation: must be given."""

    optional: tuple[Param, ...]
    """A default exists; may be given."""

    files: tuple[str, ...]
    """The paths of the files, sorted: placeholders as written
    (`@PYTHON_NAME@.py`), the `.tmpl` and `dot-` already resolved."""

    reasons: Mapping[str, str] = field(default_factory=dict)
    """Why a param of `required` has no value on this machine, by name,
    when its default said so (`git config user.name is not set`)."""

    next_steps: tuple[str, ...] = ()
    """The texts of `NEXT_STEPS` of the bootstrap and of its includes, as
    written (placeholders not rendered), in the order of the build."""


def describe(bootstrap: Bootstrap) -> Described:
    """The params of a bootstrap are the options of its effective `Params`
    that its templates and paths use, directly or through a `@computed`; a
    declared param nothing uses is not among them.

    A placeholder that is not declared is `UnknownPlaceholderError`.
    """
    return _classify(
        compose_params(bootstrap), _read(bootstrap), _steps(bootstrap)
    )[0]


@dataclass(frozen=True)
class Diagnosis:
    """What `diagnose` found; empty tuples mean a consistent bootstrap."""

    unknown: tuple[str, ...]
    """Used by a template or a path and not declared: a typo."""

    unused_own: tuple[str, ...]
    """Declared in the own `Params` class of this bootstrap and used by
    none of its files (its own and those it includes); a value marked
    `deprecated` is kept for the includers and is left out. An include is
    diagnosed by its own call."""


def diagnose(bootstrap: Bootstrap) -> Diagnosis:
    """Compare the declared params with the used ones.

    Inherited params may stay unused (`entity` never uses `title` of
    `NameParams`); the own class of a descriptor is its class body.
    `py_bootstrap.testing` fails a test on a non-empty diagnosis.
    """
    cls = compose_params(bootstrap)
    declared = set(cls.declared())
    used = {
        name.lower()
        for _, text in _texts(_read(bootstrap), _steps(bootstrap))
        for name in scan(text)
    }
    probe = cls(silent=True)
    for name in sorted(used & declared):
        probe[name]
    own = {
        name
        for name, attr in vars(bootstrap.params).items()
        if isinstance(attr, (Param, computed)) and attr.deprecated is None
    }
    return Diagnosis(
        tuple(sorted(used - declared)),
        tuple(sorted(own - used - probe.accessed)),
    )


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

    mode: int = 0o644
    """`0o755` when the source file is executable, else `0o644`: of the
    permission bits only the executable one is kept (for scripts)."""


@dataclass(frozen=True)
class Plan:
    """The files of a build, rendered."""

    dest: Path
    """Absolute: `dest.resolve()` of what the caller gave."""

    files: tuple[PlannedFile, ...]

    next_steps: tuple[str, ...] = ()
    """The texts of `NEXT_STEPS` rendered with the params of the build, in
    the order of the build (the bootstrap, then its includes); none is
    empty. What is left to the author: `build` prints them after a write."""

    warnings: tuple[str, ...] = ()
    """`@NAME@ is deprecated: <reason>` for each deprecated value that a
    path, a template or a `NEXT_STEPS` of the build names, sorted by the
    attribute name. `make_plan` also logs each at WARNING."""


def find_conflicts(plan: Plan) -> tuple[Path, ...]:
    """The destinations of the plan that exist."""
    return tuple(file.dest for file in plan.files if os.path.lexists(file.dest))


def apply_plan(plan: Plan, on_conflict: OnConflict = OnConflict.ERROR) -> None:
    """Write the files.

    `ERROR`: if anything exists, `ConflictError` with all the paths and
    nothing is written. `SKIP` keeps the existing files, `OVERWRITE`
    replaces them.
    """
    conflicts = find_conflicts(plan)
    _check_writable(plan, on_conflict)
    if conflicts and on_conflict is OnConflict.ERROR:
        raise ConflictError(
            "already exist: " + ", ".join(str(path) for path in conflicts),
            list(conflicts),
        )
    for file in plan.files:
        if file.dest in conflicts and on_conflict is OnConflict.SKIP:
            continue
        try:
            file.dest.parent.mkdir(parents=True, exist_ok=True)
            file.dest.write_bytes(file.content)
            file.dest.chmod(file.mode)
            get_logger().info("wrote %s", file.dest)
        except OSError as error:
            raise BootstrapError(
                f"cannot write {file.dest}: {error.strerror or error}"
            ) from error


def make_plan(
    bootstrap: Bootstrap, dest: Path, given: Mapping[str, str]
) -> Plan:
    """Read, render and check everything; write nothing.

    The errors come in this order: an unknown placeholder (the first, files
    in the sorted order of their paths, with its line), `UnknownParamError`
    for given names that are no option, `MissingParamsError` listing all
    the required params that were not given, `InvalidParamError`,
    `DestinationError` for a path outside `dest`, then `BootstrapError` for
    two sources that render to one destination, a path under a file, or a
    part that renders to nothing. A template that is not UTF-8 is a
    `BootstrapError` with its path.
    """
    cls = compose_params(bootstrap)
    items = _read(bootstrap)
    steps = _steps(bootstrap)
    described, probe = _classify(cls, items, steps)
    asked = {param.name for param in described.required + described.optional}
    stray = sorted(set(given) - asked)
    if stray:
        raise UnknownParamError(
            "not options of this bootstrap: " + ", ".join(stray), stray
        )
    absent = [p.name for p in described.required if p.name not in given]
    if absent:
        shown = [
            (
                f"{name} ({described.reasons[name]})"
                if name in described.reasons
                else name
            )
            for name in absent
        ]
        raise MissingParamsError(
            "required and not given: " + ", ".join(shown), absent
        )
    values = cls(given)
    get_logger().debug("params given: %s", sorted(given))
    for name in sorted(probe.accessed):
        try:
            values[name]  # a value is checked by its pattern when read
        except BootstrapError:
            raise
        except Exception as error:
            raise BootstrapError(
                f"{name}: cannot be derived: {type(error).__name__}: {error}"
            ) from error
    dest = dest.resolve()
    parts = [
        render_parts(item.file.path, values, item.file.path.as_posix())
        for item in items
    ]
    outs = [
        _destination(dest, rendered, item.file.path)
        for item, rendered in zip(items, parts, strict=True)
    ]
    _check_destinations(dest, items, parts, outs)
    for item, out in zip(items, outs, strict=True):
        get_logger().debug("plan: %s -> %s", item.file.path, out)
    files = []
    for item, out in zip(items, outs, strict=True):
        content = item.data
        if item.text is not None:
            where = item.file.path.as_posix()
            content = render(item.text, values, where).encode()
        executable = item.file.source.stat().st_mode & 0o111
        mode = 0o755 if executable else 0o644
        files.append(PlannedFile(out, content, mode))
    texts = (render(text, values, where).strip() for where, text in steps)
    warnings = _deprecation_warnings(cls, items, steps)
    for warning in warnings:
        get_logger().warning(warning)
    return Plan(
        dest,
        tuple(files),
        tuple(text for text in texts if text),
        warnings,
    )


def _deprecation_warnings(
    cls: type[Params], items: list[_Item], steps: list[tuple[str, str]]
) -> tuple[str, ...]:
    """One warning per deprecated value that a placeholder of the build
    names (not one that only a default or a `@computed` reads)."""
    named = {name for _, text in _texts(items, steps) for name in scan(text)}
    return tuple(
        f"@{name.upper()}@ is deprecated: {attr.deprecated}"
        for name, attr in sorted(cls.declared().items())
        if attr.deprecated is not None and name.upper() in named
    )


@dataclass(frozen=True)
class _Item:
    """A file of a bootstrap, read."""

    file: SourceFile
    data: bytes
    text: str | None
    """The decoded content of a template; `None` for any other file."""


def _read(bootstrap: Bootstrap) -> list[_Item]:
    """The files of a bootstrap in the sorted order of their paths."""
    items = []
    files = collect_files(bootstrap)
    for path in sorted(files, key=lambda path: path.as_posix()):
        file = files[path]
        data = file.source.read_bytes()
        text = None
        if is_template(path):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise BootstrapError(
                    f"{path.as_posix()}: a template must be UTF-8"
                ) from None
        items.append(_Item(file, data, text))
    return items


def _steps(bootstrap: Bootstrap) -> list[tuple[str, str]]:
    """`(where, text)` of every `NEXT_STEPS` of the build, `where` naming
    the bootstrap it comes from."""
    return [
        (f"NEXT_STEPS of {owner}", text)
        for owner, text in collect_next_steps(bootstrap)
    ]


def _texts(
    items: list[_Item], steps: list[tuple[str, str]]
) -> Iterator[tuple[str, str]]:
    """What is scanned for placeholders: `(where, text)` of every path and
    every template, the path as written, then every `NEXT_STEPS`."""
    for item in items:
        where = item.file.path.as_posix()
        yield where, where
        if item.text is not None:
            yield where, item.text
    yield from steps


def _classify(
    cls: type[Params], items: list[_Item], steps: list[tuple[str, str]]
) -> tuple[Described, Params]:
    """Render every path, template and `NEXT_STEPS` with a silent
    `Params`: the first unknown placeholder is the error, the names read
    are what is used."""
    probe = cls(silent=True)
    for where, text in _texts(items, steps):
        render(text, probe, where)
    options = cls.options()
    required = tuple(
        options[name]
        for name in dict.fromkeys(probe.missing)
        if name in options
    )
    optional = tuple(
        options[name]
        for name in sorted(probe.accessed)
        if name in options and name not in probe.missing
    )
    files = sorted("/".join(resolve_parts(i.file.path)) for i in items)
    reasons = {
        param.name: probe.reasons[param.name]
        for param in required
        if param.name in probe.reasons
    }
    texts = tuple(text for _, text in steps)
    return (
        Described(required, optional, tuple(files), reasons, texts),
        probe,
    )


def _check_writable(plan: Plan, on_conflict: OnConflict) -> None:
    """What would make a write fail, found before the first one: a
    destination or a directory of a file that is not a directory, a target
    that is a directory (only when it would be replaced)."""
    blocked = []
    if os.path.lexists(plan.dest) and not plan.dest.is_dir():
        blocked.append(f"{plan.dest} is not a directory")
    for file in plan.files:
        for parent in file.dest.relative_to(plan.dest).parents:
            path = plan.dest / parent
            if os.path.lexists(path) and not path.is_dir():
                text = f"{path} is not a directory"
                if text not in blocked:
                    blocked.append(text)
        if on_conflict is OnConflict.OVERWRITE and file.dest.is_dir():
            blocked.append(f"{file.dest} is a directory")
    if blocked:
        raise BootstrapError("cannot write: " + "; ".join(blocked))


def _destination(dest: Path, parts: list[str], path: PurePosixPath) -> Path:
    if any("\0" in part for part in parts):
        raise DestinationError(
            f"{path.as_posix()}: a NUL byte in the rendered path",
            "/".join(parts),
        )
    rendered = PurePosixPath(*parts)
    out = (dest / rendered).resolve()
    if rendered.is_absolute() or not out.is_relative_to(dest):
        raise DestinationError(
            f"{path.as_posix()}: renders outside the destination "
            f"({rendered.as_posix()})",
            rendered.as_posix(),
        )
    return out


def _check_destinations(
    dest: Path, items: list[_Item], parts: list[list[str]], outs: list[Path]
) -> None:
    """One destination, one source, no path under a file, no empty part."""
    for item, rendered in zip(items, parts, strict=True):
        if "" in rendered:
            raise BootstrapError(
                f"{item.file.path.as_posix()}: a part of the path renders "
                "to nothing"
            )
    owners: dict[Path, SourceFile] = {}
    for item, out in zip(items, outs, strict=True):
        if out in owners:
            raise BootstrapError(
                f"{owners[out].path.as_posix()} and "
                f"{item.file.path.as_posix()} both render to "
                f"{out.relative_to(dest).as_posix()}"
            )
        owners[out] = item.file
    for item, out in zip(items, outs, strict=True):
        for parent in out.parents:
            if parent in owners:
                raise BootstrapError(
                    f"{item.file.path.as_posix()} would be written under "
                    f"{owners[parent].path.as_posix()}, which is a file"
                )
