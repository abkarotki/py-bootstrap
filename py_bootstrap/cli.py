"""The CLI::

    bootstrap [-v | -vv | --verbosity=N] build [--dest DIR] [--force]
              [--dry-run] <bootstrap> [<params>]
    bootstrap [-v | -vv | --verbosity=N] list [--output FORMAT]

`<bootstrap>` is an id (`py/library`) or a path (begins with `./`, `../`, `/`
or `~`; see `py_bootstrap.discovery.is_path`).

Two phases of parsing: the static part first (the command, the options of
`build`, the id), then the target is loaded and its params are added to a
parser that reads the rest of the line. Only the target (its domain and
includes) is imported; `list` alone imports every domain and bootstrap.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Literal

from py_bootstrap.bootstrap import Bootstrap, compose_params
from py_bootstrap.discovery import LOGGER, Listed, list_bootstraps, load
from py_bootstrap.errors import BootstrapError
from py_bootstrap.params import Param
from py_bootstrap.plan import OnConflict, apply_plan, describe, make_plan

LEVELS = (logging.WARNING, logging.INFO, logging.DEBUG)
COMMAND = "_command"
HELP_OF_PARAMS = (
    "params depend on the bootstrap: `bootstrap build <bootstrap> --help`"
)


def get_option_name(param: Param) -> str:
    """The CLI option of a param: `author_email` is `--author-email`."""
    return "--" + param.name.replace("_", "-")


def read_params(
    namespace: argparse.Namespace, options: Mapping[str, Param]
) -> dict[str, str]:
    """The adapter from a parsed line to the `given` of `Params`: the
    options of the class that were set, by name (`None` or absent is not
    set, `""` is set and kept); `Params` stays free of argparse."""
    given = {}
    for name in options:
        value = getattr(namespace, name, None)
        if value is not None:
            given[name] = value
    return given


def regexp_validator(pattern: str, value: str) -> str:
    """The `type` of an option that has a `pattern`, as
    `partial(regexp_validator, param.pattern)`: `value` if the whole of it
    matches (`re.fullmatch`, the way `params.check_value` does; an empty
    pattern accepts any), else `argparse.ArgumentTypeError` naming the
    pattern, which argparse prints as a usage error (exit 2)."""
    if pattern and not re.fullmatch(pattern, value):
        raise argparse.ArgumentTypeError(
            f"{value!r} does not match the pattern {pattern}"
        )
    return value


def build_parser() -> argparse.ArgumentParser:
    """The root parser, `bootstrap`, with no plugin loaded.

    It has the global `-v`/`--verbosity` (WARNING by default, `-v` or
    `--verbosity=1` INFO, `-vv` or `--verbosity=2` DEBUG, more is DEBUG)
    and a sub-parser per command (now `build` and `list`; `describe` and
    `export` join it slice by slice). The sub-parser `list` has `--output`
    (`text`, the default, or `json`; anything else is a usage error) and no
    more: it takes no reference and loads nothing while the parser is
    built. The sub-parser `build` has `--dest`
    (default the current directory), `--force`, `--skip-existing` (the
    two exclude each other: a mutually exclusive group, a usage error),
    `--dry-run`, the `<bootstrap>` reference, and takes the rest of the
    line (`argparse.REMAINDER`) as the params it cannot know yet, so that
    `build <ref> --help` reaches phase 2. It is the first phase of `main`
    and what `sphinx-argparse` renders.
    """
    return _make_parser(None)


def format_listing(
    listed: Sequence[Listed], output: Literal["text", "json"]
) -> str:
    """The text of `bootstrap list` for entries already sorted, with no
    trailing newline; empty for no entries in the text form, `[]` in JSON.

    Text: one line per entry, `id`, two spaces, the description stripped
    and cut to its first line (an empty one gives the bare id, no padding);
    the ids padded to the longest; a broken one has `BROKEN: <first line
    of the reason>` in place of the description. JSON: `json.dumps`
    with `indent=2` and `ensure_ascii=False` of a list of
    `{"id", "description", "reason"}`.
    """
    if output == "json":
        return json.dumps(
            [
                {
                    "id": item.id,
                    "description": item.description,
                    "reason": item.reason,
                }
                for item in listed
            ],
            indent=2,
            ensure_ascii=False,
        )
    width = max((len(item.id) for item in listed), default=0)
    lines = []
    for item in listed:
        if item.reason is None:
            text = _cut_to_first_line(item.description)
        else:
            text = f"BROKEN: {_cut_to_first_line(item.reason)}"
        lines.append(f"{item.id:<{width}}  {text}" if text else item.id)
    return "\n".join(lines)


def _cut_to_first_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[0].strip() if lines else ""


def build_target_parser(reference: str) -> argparse.ArgumentParser:
    """The root parser of `build_parser`, with the params of one bootstrap
    added to its sub-parser `build`: the second phase of `main`, and the
    parser that prints `bootstrap build <reference> --help`.

    A required param is a required option; an optional one shows its
    `cli_help` (how a default is derived, never the value) and its `pattern`
    if it has one; the
    help has the description of the bootstrap and the number of its files
    (data of `plan.describe`). Each option of the class is added with
    `type=partial(regexp_validator, param.pattern)`, so a bad value is a
    usage error (exit 2) before any plan.
    A bootstrap that cannot be loaded is a `BrokenBootstrapError` or an
    `UnknownBootstrapError`.
    """
    return _make_parser(load(reference))


def main(argv: Sequence[str] | None = None) -> int:
    """Run; return the exit code.

    0 on success. A `BootstrapError` prints its message to stderr and gives
    1. A usage error and `--help` are argparse's standard flow: it prints
    and raises `SystemExit` (2 and 0), which `main` does not intercept.

    `--dry-run` prints the files that would be written, one path per line,
    and writes nothing.

    `list` loads no reference and parses the line once: it prints
    `format_listing(list_bootstraps(), root_ns.output)` and a newline, and
    nothing at all for an empty text listing, and gives 0 even if entries
    are broken. `-v` adds an INFO line per domain, imported or not.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    root_ns = build_parser().parse_args(args)
    logger = logging.getLogger(LOGGER)
    handlers = list(logger.handlers)
    _set_verbosity(logger, root_ns.verbosity)
    try:
        if getattr(root_ns, COMMAND) == "list":
            return _run_list(root_ns)
        bootstrap = load(root_ns.reference)
        logger.info("loaded %s", bootstrap.id)
        namespace = _make_parser(bootstrap).parse_args(args)
        return _run_build(bootstrap, namespace)
    except BootstrapError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        logger.handlers[:] = handlers


def _set_verbosity(logger: logging.Logger, verbosity: int) -> None:
    """0 is WARNING, 1 INFO, 2 and more DEBUG; a handler to stderr."""
    logger.setLevel(LEVELS[max(0, min(verbosity, len(LEVELS) - 1))])
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.handlers[:] = [handler]


def _make_parser(bootstrap: Bootstrap | None) -> argparse.ArgumentParser:
    """The root parser; with a `bootstrap` the `build` sub-parser has the
    params of that bootstrap, else it takes the rest of the line."""
    parser = argparse.ArgumentParser(
        prog="bootstrap",
        description="Generate the skeleton of a Python project.",
    )
    parser.add_argument(
        "-v",
        action="count",
        dest="verbosity",
        default=0,
        help="more logging: -v is INFO, -vv is DEBUG",
    )
    parser.add_argument(
        "--verbosity",
        type=int,
        metavar="N",
        dest="verbosity",
        default=0,
        help="0 is WARNING (default), 1 INFO, 2 and more DEBUG",
    )
    commands = parser.add_subparsers(
        dest=COMMAND, required=True, metavar="command"
    )
    _add_build(commands, bootstrap)
    list_parser = commands.add_parser(
        "list", help="list the installed bootstraps"
    )
    list_parser.add_argument(
        "--output",
        choices=("text", "json"),
        default="text",
        help="the format of the list (default: text)",
    )
    return parser


def _add_build(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    bootstrap: Bootstrap | None,
) -> None:
    build_parser = commands.add_parser(
        "build",
        help="build a bootstrap into a directory",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Build a bootstrap into a directory.",
        epilog=HELP_OF_PARAMS if bootstrap is None else None,
    )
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
        text = " ".join(
            part
            for part in (
                param.cli_help,
                f"(pattern: {param.pattern})" if param.pattern else "",
            )
            if part
        )
        group.add_argument(
            get_option_name(param),
            dest=param.name,
            type=partial(regexp_validator, param.pattern),
            required=param in described.required,
            default=None,
            help=text.replace("%", "%%"),
        )
        option = f"{get_option_name(param)} {param.name.upper()}"
        shown.append(option if param in described.required else f"[{option}]")
    build_parser.usage = " ".join(
        [
            f"{build_parser.prog} [-h] [--dest DEST]",
            "[--force | --skip-existing] [--dry-run] <bootstrap>",
            *shown,
        ]
    ).replace("%", "%%")


def _run_list(namespace: argparse.Namespace) -> int:
    text = format_listing(list_bootstraps(), namespace.output)
    if text:
        print(text)
    return 0


def _run_build(bootstrap: Bootstrap, namespace: argparse.Namespace) -> int:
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
    return 0
