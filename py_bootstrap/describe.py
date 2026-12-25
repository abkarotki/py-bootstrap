"""The programmatic API of `describe`; the CLI is a thin layer over it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.discovery import load
from py_bootstrap.params import Param
from py_bootstrap.plan import describe as describe_plan


def describe(reference: str | Path) -> dict[str, Any]:
    """What the bootstrap `reference` asks for, as plain data that
    `json.dumps` takes: the same dict that `bootstrap describe <reference>
    --output json` prints.

    `reference` is an id (`"py/library"`) or a path, as in `build`. A
    bootstrap that cannot be loaded is a `BrokenBootstrapError` or an
    `UnknownBootstrapError`; a placeholder that is not declared is an
    `UnknownPlaceholderError`. Nothing is written and no `given` is needed.
    """
    return describe_bootstrap(load(reference))


def describe_bootstrap(bootstrap: Bootstrap) -> dict[str, Any]:
    """The dict of `describe` for a bootstrap that is already loaded (the
    CLI has loaded it to read its params).

    Keys, in this order::

        "id", "description"            the id and the whole description
        "required": [
            {"name", "pattern", "cli_help", "reason", "deprecated"}
        ]
        "optional": [
            {"name", "pattern", "cli_help", "default", "default_from",
             "deprecated"}
        ]
        "files": [str]                 sorted, placeholders as written
        "next_steps": [str]            the `NEXT_STEPS` texts, as written

    The lists are those of `plan.describe`, in its order. `default` is the
    string of a default that is a plain string, and `None` (`null`) for one
    that is derived by a function: its value is not shown, `default_from`
    says where it comes from (`"git config user.name"`, or `"derived"` for
    a function that does not say), and is `None` for a plain default. The
    classification into `required` and `optional` runs the functions, as
    `plan.describe` and `build --help` do, so it is true for this machine:
    `author` is required where there is no git config, and its `reason` is
    then `"git config user.name is not set"` (`None` for a param that has
    no default at all). `next_steps` is the text of `NEXT_STEPS` of the
    bootstrap, then of each of its includes (those that have one), stripped
    and with the `@NAME@` placeholders as written; empty for none.
    `deprecated` is `None` or the reason of a deprecated `Param`.
    """
    described = describe_plan(bootstrap)
    return {
        "id": bootstrap.id,
        "description": bootstrap.description,
        "required": [
            {
                **_entry(param),
                "reason": described.reasons.get(param.name),
                "deprecated": param.deprecated,
            }
            for param in described.required
        ],
        "optional": [
            {
                **_entry(param),
                "default": _default(param),
                "default_from": param.default_from,
                "deprecated": param.deprecated,
            }
            for param in described.optional
        ],
        "files": list(described.files),
        "next_steps": list(described.next_steps),
    }


def _entry(param: Param) -> dict[str, Any]:
    return {
        "name": param.name,
        "pattern": param.pattern,
        "cli_help": param.cli_help,
    }


def _default(param: Param) -> str | None:
    return param.default if isinstance(param.default, str) else None
