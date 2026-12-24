"""Small helpers shared by the tests of the 1.0 core.

Fixtures of bootstraps are directories: `tst_bootstraps/` holds bootstraps
referenced by a path (no entry point, no install), `tst_domains/` holds
importable packages of domains that the tests put on `sys.path` and name in
a patched `importlib.metadata.entry_points`. Neither is a package of
`tests`, so the discovery of the tests never imports them.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import io
import logging
import os
import shutil
import sys
import tempfile
import textwrap
import unittest
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest import mock

from py_bootstrap.__main__ import main
from py_bootstrap.params import Param, Params, computed, git_config

FIXTURES = Path(__file__).parent / "tst_bootstraps"
DOMAINS = Path(__file__).parent / "tst_domains"


def make_tmp(test: unittest.TestCase) -> Path:
    """A temporary directory, removed when the test ends."""
    path = Path(tempfile.mkdtemp()).resolve()
    test.addCleanup(shutil.rmtree, path, True)
    return path


def write_files(root: Path, files: Mapping[str, str | bytes]) -> Path:
    """Write `files` (path to text or bytes) under `root`; return `root`."""
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8", newline="")
        else:
            path.write_bytes(data)
    return root


def write_bootstrap(
    test: unittest.TestCase,
    files: Mapping[str, str | bytes],
    body: str = "",
    *,
    description: str = "A test",
    name: str = "bootstrap",
    header: str = "",
) -> Path:
    """A bootstrap by path in a temporary directory: `files`, and a
    descriptor whose `Params` class has `body` (source of its attributes;
    `Param` and `computed` are in scope) and whose module has `header`
    (source of more attributes: `NEXT_STEPS = "..."`). Modules it loads are
    purged."""
    purge_path_modules(test)
    source = (
        "from py_bootstrap.params import Param, Params as _Base, computed\n\n"
        f"DESCRIPTION = {description!r}\n"
        + (textwrap.dedent(header).strip() + "\n" if header else "")
        + "\n\n"
        "class Params(_Base):\n"
        + textwrap.indent(textwrap.dedent(body) or "...", "    ")
        + "\n"
    )
    return write_files(make_tmp(test) / name, {"__init__.py": source, **files})


def chdir(test: unittest.TestCase, path: Path) -> None:
    """Change the working directory until the test ends."""
    before = Path.cwd()
    os.chdir(path)
    test.addCleanup(os.chdir, before)


def isolate_git(test: unittest.TestCase, config: str | None) -> None:
    """Fix `git config`: the global file is `config` (none: empty), no system
    file, and the working directory is a temporary one that git does not leave
    to look for a repository above it."""
    tmp = make_tmp(test)
    gitconfig = tmp / "gitconfig"
    gitconfig.write_text(config or "", encoding="utf-8")
    cwd = tmp / "cwd"
    cwd.mkdir()
    env = {
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(tmp),
    }
    test.enterContext(mock.patch.dict(os.environ, env))
    chdir(test, cwd)


def purge_path_modules(test: unittest.TestCase) -> None:
    """Drop from `sys.modules`, when the test ends, the modules that the test
    loaded from a temporary directory or from `tst_bootstraps/`."""
    before = set(sys.modules)
    roots = (
        str(Path(tempfile.gettempdir()).resolve()),
        str(FIXTURES.resolve()),
    )

    def purge() -> None:
        for name in set(sys.modules) - before:
            file = getattr(sys.modules[name], "__file__", None)
            if file and str(Path(file).resolve()).startswith(roots):
                del sys.modules[name]

    test.addCleanup(purge)


def isolate_logging(test: unittest.TestCase) -> None:
    """Restore the level and the handlers of the root logger and of
    `py_bootstrap` when the test ends, whatever it changed."""
    for logger in (logging.getLogger(), logging.getLogger("py_bootstrap")):
        level, handlers = logger.level, list(logger.handlers)
        test.addCleanup(_restore_logger, logger, level, handlers)


def _restore_logger(
    logger: logging.Logger, level: int, handlers: list[logging.Handler]
) -> None:
    logger.setLevel(level)
    logger.handlers[:] = handlers


def patch_entry_points(
    test: unittest.TestCase, entries: Sequence[tuple[str, str]]
) -> None:
    """The group `py_bootstrap` of `importlib.metadata.entry_points` is
    `entries` (name, package); another group has a decoy."""
    points = importlib.metadata.EntryPoints(
        [
            importlib.metadata.EntryPoint(name, value, "py_bootstrap")
            for name, value in entries
        ]
        + [importlib.metadata.EntryPoint("decoy", "tstdom_good", "other")]
    )

    def fake(**params: str) -> importlib.metadata.EntryPoints:
        return points.select(**params)

    test.enterContext(mock.patch("importlib.metadata.entry_points", fake))


def forbid_entry_points(test: unittest.TestCase) -> None:
    """Any look at the entry points fails the test."""

    def fail(**params: str) -> importlib.metadata.EntryPoints:
        raise AssertionError("the entry points must not be read here")

    test.enterContext(mock.patch("importlib.metadata.entry_points", fail))


def _purge_package(package: str) -> None:
    """Drop the package and its submodules from `sys.modules`."""
    for name in [
        n for n in sys.modules if n == package or n.startswith(package + ".")
    ]:
        del sys.modules[name]


def _purge_domains() -> None:
    for name in [n for n in sys.modules if n.startswith("tstdom_")]:
        del sys.modules[name]


def use_domains(
    test: unittest.TestCase, entries: Sequence[tuple[str, str]]
) -> None:
    """Make the packages of `tst_domains/` importable and name them as the
    domains `entries` (domain, package); no module of them stays after."""
    _purge_domains()
    sys.path.insert(0, str(DOMAINS))
    test.addCleanup(sys.path.remove, str(DOMAINS))
    test.addCleanup(_purge_domains)
    importlib.invalidate_caches()
    patch_entry_points(test, entries)


class TstDescription(Params):
    """A param with a constant default, as a test double of a mixin."""

    description = Param("")


class TstAuthor(Params):
    """Params whose defaults come from `git config`."""

    author = Param(git_config("user.name"))
    author_email = Param(git_config("user.email"))


class TstPython(Params):
    """A param with a pattern and a derived value that reads it."""

    python = Param("3.13", pattern=r"3\.\d+")

    @computed
    def python_version_minor(self) -> str:
        return self.python.split(".")[1]


def make_domain_package(
    test: unittest.TestCase, package: str, bootstraps: Mapping[str, str]
) -> None:
    """A domain package `package` in a temporary directory on `sys.path`;
    `bootstraps` maps a directory name to the source of its `__init__.py`.
    Name it in `patch_entry_points` (or `use_domains`, called before)."""
    root = make_tmp(test)
    write_files(
        root,
        {
            f"{package}/__init__.py": "",
            **{
                f"{package}/{name}/__init__.py": source
                for name, source in bootstraps.items()
            },
        },
    )
    sys.path.insert(0, str(root))
    test.addCleanup(sys.path.remove, str(root))
    importlib.invalidate_caches()

    test.addCleanup(_purge_package, package)


def make_pathless_domain(test: unittest.TestCase, package: str) -> None:
    """A domain package `package` whose `__init__.py` sets `__path__ = []`,
    on `sys.path`. Name it in `patch_entry_points`."""
    root = make_tmp(test)
    write_files(root, {f"{package}/__init__.py": "__path__ = []\n"})
    sys.path.insert(0, str(root))
    test.addCleanup(sys.path.remove, str(root))
    importlib.invalidate_caches()

    test.addCleanup(_purge_package, package)


def make_zip_domain(
    test: unittest.TestCase, package: str, bootstraps: Sequence[str]
) -> Path:
    """A domain package `package` that lives inside a zip archive put on
    `sys.path`, with a bootstrap per name of `bootstraps`; returns the
    archive. Name the domain in `patch_entry_points` (or `use_domains`).

    Python imports from a zip (`package.__path__` is `<file>.zip/<package>`,
    no directory), and so it does for a wheel or a `.pyz` put on `sys.path`
    and for the bundles of zipapp, pex or shiv.
    """
    archive = make_tmp(test) / f"{package}.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(f"{package}/__init__.py", "")
        for name in bootstraps:
            handle.writestr(
                f"{package}/{name}/__init__.py",
                "from py_bootstrap.params import Params as B\n"
                'DESCRIPTION = "In an archive"\n\n\nclass Params(B): ...\n',
            )
    sys.path.insert(0, str(archive))
    importlib.invalidate_caches()

    def undo() -> None:
        sys.path.remove(str(archive))
        sys.path_importer_cache.pop(str(archive), None)
        for name in [
            n
            for n in sys.modules
            if n == package or n.startswith(package + ".")
        ]:
            del sys.modules[name]

    test.addCleanup(undo)
    return archive


IMPORT_LOG: list[str] = []
"""Descriptors of fixtures append to it when they are imported, so a test
can count the imports; `clear_import_log` empties it for the test."""


def clear_import_log(test: unittest.TestCase) -> None:
    IMPORT_LOG.clear()
    test.addCleanup(IMPORT_LOG.clear)


def make_domain_tree(
    test: unittest.TestCase,
    package: str,
    files: Mapping[str, str | bytes],
    *,
    linked: bool = False,
) -> Path:
    """A domain package `package` in a temporary directory on `sys.path`;
    `files` maps a path inside the package (`__init__.py` is its domain
    file, `entity/__init__.py` a descriptor) to its content. Name it in
    `patch_entry_points`. Returns the real directory of the package. With
    `linked` the entry of `sys.path` is a symlink to it, so the package
    reports a path through a link."""
    root = make_tmp(test)
    write_files(
        root,
        {
            f"{package}/__init__.py": "",
            **{f"{package}/{name}": data for name, data in files.items()},
        },
    )
    entry = root
    if linked:
        entry = make_tmp(test) / "link"
        entry.symlink_to(root, target_is_directory=True)
    sys.path.insert(0, str(entry))
    test.addCleanup(sys.path.remove, str(entry))
    importlib.invalidate_caches()

    test.addCleanup(_purge_package, package)
    return root / package


def run(argv: Sequence[str]) -> tuple[int, str, str]:
    """`main(argv)`: the exit code, what it printed, what it complained of."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()
