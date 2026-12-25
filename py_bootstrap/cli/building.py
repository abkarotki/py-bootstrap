"""The command `build`: a bootstrap into a directory."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from functools import partial
from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap, compose_params
from py_bootstrap.cli.common import (
    Command,
    get_option_name,
    get_param_help,
    next_steps_lines,
    read_params,
    regexp_validator,
)
from py_bootstrap.params import Param
from py_bootstrap.plan import OnConflict, apply_plan, describe, make_plan

DESCRIPTION = "Build a bootstrap into a directory."
HELP_OF_PARAMS = (
    "params depend on the bootstrap: `bootstrap build <bootstrap> --help`"
)


def prepare_cli_parser(
    build_parser: argparse.ArgumentParser, bootstrap: Bootstrap | None
) -> None:
    """The options of `build`; with a `bootstrap` also its params, else the
    rest of the line is taken as the params it cannot know yet."""
    build_parser.description = DESCRIPTION
    if bootstrap is None:
        build_parser.epilog = HELP_OF_PARAMS
    build_parser.add_argument(
        "--dest",
        type=Path,
        default=Path("."),
        help="the directory to build into",
    )
    conflict = build_parser.add_mutually_exclusive_group()
    conflict.add_argument(
        "--force", action="store_true", help="overwrite the existing files"
    )
    conflict.add_argument(
        "--skip-existing",
        action="store_true",
        help="keep the existing files and write the others",
    )
    build_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the files that would be written, write nothing",
    )
    build_parser.add_argument(
        "reference", metavar="<bootstrap>", help="an id or a path"
    )
    if bootstrap is None:
        build_parser.add_argument(
            "params",
            nargs=argparse.REMAINDER,
            metavar="<params>",
            help="the params of the bootstrap",
        )
        return
    described = describe(bootstrap)
    build_parser.description = (
        f"{bootstrap.description}\n\n{len(described.files)} files"
    )
    group = build_parser.add_argument_group("params of the bootstrap")
    shown = []
    for param in described.required + described.optional:
        text = get_param_help(
            param.cli_help,
            param.pattern,
            _note(param, described.reasons),
            param.deprecated,
        )
        group.add_argument(
            get_option_name(param.name),
            dest=param.name,
            type=partial(regexp_validator, param.pattern),
            required=param in described.required,
            default=None,
            help=text.replace("%", "%%"),
        )
        option = f"{get_option_name(param.name)} {param.name.upper()}"
        shown.append(option if param in described.required else f"[{option}]")
    build_parser.usage = " ".join(
        [
            f"{build_parser.prog} [-h] [--dest DEST]",
            "[--force | --skip-existing] [--dry-run] <bootstrap>",
            *shown,
        ]
    ).replace("%", "%%")


def _note(param: Param, reasons: Mapping[str, str]) -> str:
    """What `--help` says of a derived default: where it comes from, or why
    the param is required here. A plain default shows nothing."""
    if param.name in reasons:
        return f"(required: {reasons[param.name]})"
    if param.default_from:
        return f"(default: {param.default_from})"
    return ""


def run(namespace: argparse.Namespace, bootstrap: Bootstrap | None) -> int:
    """Make the plan and apply it, or print its paths for `--dry-run`.

    After a write the `next steps:` block of the plan is printed (nothing
    for a bootstrap with none, nothing under `--dry-run`). A deprecated
    value named by a file is a WARNING of the log (`make_plan`), not
    output."""
    assert bootstrap is not None, "build gets its target"
    if namespace.force:
        on_conflict = OnConflict.OVERWRITE
    elif namespace.skip_existing:
        on_conflict = OnConflict.SKIP
    else:
        on_conflict = OnConflict.ERROR
    given = read_params(namespace, compose_params(bootstrap).options())
    plan = make_plan(bootstrap, namespace.dest, given)
    if namespace.dry_run:
        for path in sorted(
            file.dest.relative_to(plan.dest).as_posix() for file in plan.files
        ):
            print(path)
    else:
        apply_plan(plan, on_conflict)
        if plan.next_steps:
            print("\n".join(next_steps_lines(plan.next_steps)))
    return 0


COMMAND = Command(
    cli_help="build a bootstrap into a directory",
    prepare_cli_parser=prepare_cli_parser,
    run=run,
    needs_reference=True,
    cli_formatter_cls=argparse.RawDescriptionHelpFormatter,
)
