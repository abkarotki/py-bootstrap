"""The command `test`: the contract of a bootstrap, for its author."""

from __future__ import annotations

import argparse
from functools import partial

from py_bootstrap.bootstrap import Bootstrap, compose_params
from py_bootstrap.cli.common import (
    Command,
    get_option_name,
    get_param_help,
    read_params,
    regexp_validator,
)
from py_bootstrap.errors import BootstrapError
from py_bootstrap.params import Param
from py_bootstrap.plan import describe
from py_bootstrap.testing import check_bootstrap

HELP_OF_PARAMS = (
    "params depend on the bootstrap: `bootstrap test <bootstrap> --help`"
)


def prepare_cli_parser(
    test_parser: argparse.ArgumentParser, bootstrap: Bootstrap | None
) -> None:
    """The options of `test`: the `<bootstrap>` reference, and the params it
    needs, as `build` has them: with a `bootstrap` its params are options
    (a required one that is missing is a usage error), in the first phase
    the rest of the line is taken as the params it cannot know yet. If
    `describe` fails on the bootstrap (a placeholder that is not declared),
    the declared params of the composed class are the options, all of them
    optional, so that `run` can report the faults (a required value that
    is missing is not one of them there: the plan names the undeclared
    placeholder first). No `--dest`: the build
    goes to a temporary directory."""
    test_parser.add_argument(
        "reference", metavar="<bootstrap>", help="an id or a path"
    )
    if bootstrap is None:
        test_parser.epilog = HELP_OF_PARAMS
        test_parser.add_argument(
            "params",
            nargs=argparse.REMAINDER,
            metavar="<params>",
            help="the params of the bootstrap",
        )
        return
    test_parser.description = bootstrap.description
    group = test_parser.add_argument_group("params of the bootstrap")
    for param, required in _list_options(bootstrap):
        group.add_argument(
            get_option_name(param.name),
            dest=param.name,
            type=partial(regexp_validator, param.pattern),
            required=required,
            default=None,
            help=get_param_help(
                param.cli_help,
                param.pattern,
                deprecated=param.deprecated,
            ).replace("%", "%%"),
        )


def _list_options(bootstrap: Bootstrap) -> list[tuple[Param, bool]]:
    """The params of the target as options, with whether each is required:
    what `describe` shows, else (it fails on the faults `test` reports) the
    declared params of the composed class, none required."""
    try:
        described = describe(bootstrap)
    except BootstrapError:
        return [
            (param, False)
            for param in compose_params(bootstrap).options().values()
        ]
    return [(param, True) for param in described.required] + [
        (param, False) for param in described.optional
    ]


def run(namespace: argparse.Namespace, bootstrap: Bootstrap | None) -> int:
    """Check the bootstrap with `check_bootstrap` and its params from the
    namespace (`read_params`). One line per problem to stdout and 1, or
    `<id>: ok` and 0. A bootstrap that cannot be loaded is not a problem
    line: `main` reports it as for any command and exits with 1."""
    assert bootstrap is not None, "test gets its target"
    given = read_params(namespace, compose_params(bootstrap).options())
    problems = check_bootstrap(bootstrap, given)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"{bootstrap.id}: ok")
    return 0


COMMAND = Command(
    cli_help="check a bootstrap against the contract of the framework",
    prepare_cli_parser=prepare_cli_parser,
    run=run,
    needs_reference=True,
)
