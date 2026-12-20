"""Small helpers shared by the tests of the 1.0 core.

Fixtures of bootstraps are directories: `tst_bootstraps/` holds bootstraps
referenced by a path (no entry point, no install), `tst_domains/` holds
importable packages of domains that the tests put on `sys.path` and name in
a patched `importlib.metadata.entry_points`. Neither is a package of
`tests`, so the discovery of the tests never imports them.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import logging
import os
import shutil
import sys
import tempfile
import textwrap
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest import mock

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
) -> Path:
    """A bootstrap by path in a temporary directory: `files`, and a
    descriptor whose `Params` class has `body` (source of its attributes;
    `Param` and `computed` are in scope). Modules it loads are purged."""
    purge_path_modules(test)
    source = (
        "from py_bootstrap.params import Param, Params as _Base, computed\n\n"
        f"DESCRIPTION = {description!r}\n\n\n"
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
