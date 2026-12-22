"""The CLI::

    bootstrap [-v | -vv | --verbosity=N] build [--dest DIR] [--force]
              [--dry-run] <bootstrap> [<params>]
    bootstrap [-v | -vv | --verbosity=N] describe [--output FORMAT]
              <bootstrap>
    bootstrap [-v | -vv | --verbosity=N] export [--dest DIR] [--force]
              [--dry-run] <bootstrap>
    bootstrap [-v | -vv | --verbosity=N] list [--output FORMAT]

`<bootstrap>` is an id (`py/library`) or a path (begins with `./`, `../`, `/`
or `~`; see `py_bootstrap.discovery.is_path`).

Two phases of parsing: the static part first (the command, the options of
`build`, the id), then the target is loaded and its params are added to a
parser that reads the rest of the line. Only the target (its domain and
includes) is imported; `list` alone imports every domain and bootstrap.

`py_bootstrap.__main__` runs the parsers; each command is a module of this
package, `common` is what they share, and `COMMANDS` is the map of them. The
name of a command is its key in that map and nowhere else.
"""

from __future__ import annotations

import argparse

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.cli import building, describing, exporting, listing, testing
from py_bootstrap.cli.common import CLI_COMMAND_NAME, Command
from py_bootstrap.discovery import load

COMMANDS: dict[str, Command] = {
    "build": building.COMMAND,
    "describe": describing.COMMAND,
    "export": exporting.COMMAND,
    "list": listing.COMMAND,
    "test": testing.COMMAND,
}


def build_parser() -> argparse.ArgumentParser:
    """The root parser, `bootstrap`, with no plugin loaded.

    It has the global `-v`/`--verbosity` (WARNING by default, `-v` or
    `--verbosity=1` INFO, `-vv` or `--verbosity=2` DEBUG, more is DEBUG)
    and a sub-parser per command of `COMMANDS` (`build`, `describe`,
    `export` and `list`). The sub-parser `describe` has `--output` (as
    `list`) and the `<bootstrap>` reference, and no params; `export` has
    `--dest`, `--force`, `--dry-run` and the reference, and no params.
    The sub-parser `list` has `--output` (`text`, the default, or `json`;
    anything else is a usage error) and no more: it takes no reference and
    loads nothing while the parser is built. The sub-parser `build` has `--dest`
    (default the current directory), `--force`, `--skip-existing` (the
    two exclude each other: a mutually exclusive group, a usage error),
    `--dry-run`, the `<bootstrap>` reference, and takes the rest of the
    line (`argparse.REMAINDER`) as the params it cannot know yet, so that
    `build <ref> --help` reaches phase 2. It is the first phase of `main`
    and what `sphinx-argparse` renders.
    """
    return make_parser(None)


def build_target_parser(
    reference: str, command: str = "build"
) -> argparse.ArgumentParser:
    """The root parser of `build_parser`, with the params of one bootstrap
    added to the sub-parser of `command` (`build` by default): the second
    phase of `main`, and the parser that prints
    `bootstrap build <reference> --help`.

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
    return make_parser(load(reference), command)


def make_parser(
    bootstrap: Bootstrap | None, command: str | None = None
) -> argparse.ArgumentParser:
    """The root parser. The `bootstrap` goes to the sub-parser of the
    `command` alone (`prepare_cli_parser(sub, bootstrap)`); every other
    sub-parser gets `None`, so a command does no work for a bootstrap that
    is not its own (`describe` does not probe `build`'s params, nor read
    the git config for them). Without a `bootstrap`, `command` is ignored."""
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
        dest=CLI_COMMAND_NAME, required=True, metavar="command"
    )
    for name, entry in COMMANDS.items():
        sub = commands.add_parser(
            name,
            help=entry.cli_help,
            formatter_class=entry.cli_formatter_cls,
        )
        entry.prepare_cli_parser(sub, bootstrap if name == command else None)
    return parser
