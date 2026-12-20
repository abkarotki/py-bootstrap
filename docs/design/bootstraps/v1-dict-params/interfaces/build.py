"""The programmatic API of `build`; the CLI is a thin layer over it."""

from __future__ import annotations

from pathlib import Path

from py_bootstrap.plan import OnConflict, Plan


def build(
    bootstrap: str | Path,
    dest: Path,
    *,
    on_conflict: OnConflict = OnConflict.ERROR,
    dry_run: bool = False,
    **params: str,
) -> Plan:
    """Build a bootstrap into `dest` and return the plan that was applied.

    `bootstrap` is an id (`"py/library"`) or a path (a `Path`, or a string
    that begins with `./`, `../`, `/` or `~`).
    `params` are the values of the params by name (`name="order"`).
    With `dry_run` nothing is written and the plan is only returned.
    Any `BootstrapError` leaves `dest` untouched.
    """
    raise NotImplementedError
