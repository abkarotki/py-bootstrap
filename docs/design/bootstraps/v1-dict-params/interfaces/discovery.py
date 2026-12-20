"""Domains and bootstraps, found without importing what is not the target.

A package adds a domain by an entry point of the group `py_bootstrap`: the
name of the entry point is the domain, the value is the package of the
domain (`ingots.py_bootstrap`). A subdirectory of it is a bootstrap if its
name matches `^[a-z]\\w*$` and it has an `__init__.py` with `DESCRIPTION`.
A domain `__all__` lists the bootstraps it offers; the others are hidden
but may be included.
"""

from __future__ import annotations

from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap


def split_id(bootstrap_id: str) -> tuple[str, str]:
    """`domain/name` into its two parts; else `UnknownBootstrapError`."""
    raise NotImplementedError


def domains() -> tuple[str, ...]:
    """The names of the domains, sorted, from the metadata alone: no
    package is imported."""
    raise NotImplementedError


def is_path(reference: str) -> bool:
    """A reference is a path if it begins with `./`, `../`, `/` or `~`;
    any other is an id. The file system is not looked at."""
    raise NotImplementedError


def load(reference: str | Path) -> Bootstrap:
    """Load one bootstrap with its includes and the params of its domain.

    An id (`domain/name`) is looked up in the installed domains; only the
    packages of this bootstrap and its includes are imported.
    A path (`is_path`, or a `Path`) is the bootstrap directory itself: the
    id of the result is its directory name, it has no domain and so no
    domain `PARAMS`; its `INCLUDES` are ids or paths relative to it.
    `UnknownBootstrapError` if there is none or it is hidden;
    `BrokenBootstrapError` if it cannot be loaded.
    """
    raise NotImplementedError
